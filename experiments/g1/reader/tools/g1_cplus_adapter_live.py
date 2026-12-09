#!/usr/bin/env python3
"""G1 R0: source-identical C+ with reader-owned build admission, two bounded assessments.

PoC-only. No spacecraft SAFE-exit command. Frozen v0.4 policy is unchanged.
This consolidated reader uses adapter-bound native identities, a verified build
record, explicit S3 coverage and an isolated read-only re-observation request.
Source TM is producer-observed *parsed* TM; evidence omissions are deliberate
post-capture projections and MUST NOT be called downlink losses.

The first assessment runs before any re-observation. The second uses a NEW
five-second window on the SAME simulator, retaining the original fault-entry
context but never using the first window's HK to fill the second.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import math
import os
import struct
import subprocess
import sys
import uuid

from r105b_runtime import BoundRuntime, set_nominal_at_obt
from g1_svf14_contract import SVF as SVF14_PIN, SIM as REQUIRED_SIM_SHA, check_link_counters, check_recorded_health
from g1_s3_coverage import inspect_s3
from g1_reobservation import correlate_read_only, check_post_clear_events, check_stimulus, admit_release_guard
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_digest(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def as_json(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def load_json(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(result, dict), f"JSON object required: {path}")
    return result


def load_evaluator(evaluator_path: Path):
    need(evaluator_path.is_file(), f"missing frozen evaluator: {evaluator_path}")
    need(file_digest(evaluator_path) == 'd73df85e728eec9fca01fe817263a9a27aaddd5d19b77b0fa42158f0d46f11f7',
         'frozen v0.4 evaluator bytes changed')
    spec = importlib.util.spec_from_file_location("g1_eval_frozen_v0_4", evaluator_path)
    need(spec is not None and spec.loader is not None, "cannot import v0.4")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    need(mod.WINDOW_S == 5.0 and mod.MIN_SAMPLES == 5 and
         mod.LIMIT_RAW == 1250 and mod.SAFE_MODE == 1,
         "v0.4 experiment policy unexpectedly changed")
    return mod


ENTITY_REFS = {
    ("telemetry", "obc.temperature_raw"),
    ("telemetry", "obc.mode"),
    ("events", "obc.thermal_hard_limit"),
    ("events", "obc.safe_entry"),
    ("faults", "obc.thermal_high_fault"),
    ("modes", "SAFE"),
}


def admit_core(core_dir: Path, ev) -> dict:
    """Consume actual Core-exported surfaces; reject missing/changed semantics."""
    manifest = load_json(core_dir / "integration_input_manifest.json")
    need(manifest.get("kind") == "orbitfabric.integration_input_set" and
         manifest.get("load_result") == "loaded" and
         manifest.get("lint_result") == "passed", "Core input set not accepted")
    surfaces = {row["role"]: row for row in manifest["surfaces"]}
    for role in ("entity_index", "mission_snapshot", "lint_report", "relationship_manifest"):
        row = surfaces[role]
        need(row["status"] == "available", f"Core export missing {role}")
        path = core_dir / row["path"]
        need(path.is_file() and file_digest(path) == row["sha256"],
             f"Core surface digest mismatch: {role}")
    index = load_json(core_dir / surfaces["entity_index"]["path"])
    snap = load_json(core_dir / surfaces["mission_snapshot"]["path"])
    actual = {(e["domain"], e["id"]) for e in index["entities"]}
    need(ENTITY_REFS <= actual, f"Core EntityRefs absent: {sorted(ENTITY_REFS-actual)}")
    need(snap["result"] == "loaded" and snap["mission"]["id"] ==
         index["mission"]["id"] == manifest["mission"]["id"] ==
         "safe_thermal_evidence_demo", "Core mission identity mismatch")
    model = snap["model"]
    temp = next(t for t in model["telemetry"] if t["id"] == "obc.temperature_raw")
    mode = next(t for t in model["telemetry"] if t["id"] == "obc.mode")
    fault = next(f for f in model["faults"] if f["id"] == "obc.thermal_high_fault")
    need(temp["type"] == "int16" and temp["unit"] == "raw_count" and
         temp["limits"]["critical_high"] == ev.LIMIT_RAW and temp["source"] == "obc",
         "Core/assessor temperature type or threshold drift")
    need(mode["type"] == "enum" and "SAFE" in mode["enum"], "Core SAFE mismatch")
    condition = fault["condition"]
    need(condition["telemetry"] == "obc.temperature_raw" and
         condition["operator"] == ">" and condition["value"] == ev.LIMIT_RAW and
         fault["recovery"]["mode_transition"] == "SAFE", "Core fault semantic drift")
    need({"obc.thermal_hard_limit", "obc.safe_entry"} <=
         {e["id"] for e in model["events"]}, "Core fault/SAFE events absent")
    return {
        "mission": manifest["mission"],
        "core_version": manifest["orbitfabric_version"],
        "core_input_set_sha256": manifest["input_set_sha256"],
        "entity_binding": {
            "telemetry:obc.temperature_raw": "TM(3,25)/HK1 signed BE int16 offset 1",
            "telemetry:obc.mode": "TM(3,25)/HK3 mode byte 1; SAFE=1",
            "events:obc.thermal_hard_limit": "TM(5,4) event 0x0051; float32 BE aux",
            "events:obc.safe_entry": "TM(5,4) event 0x0002",
        },
    }


def packet_is_hk(packet: dict, set_id: int) -> bool:
    return ((packet["service"], packet["subservice"]) == (3, 25)
            and packet["app_data_hex"].startswith(f"{set_id:02x}"))


def event_id(packet: dict) -> int | None:
    if packet["service"] != 5:
        return None
    return int.from_bytes(bytes.fromhex(packet["app_data_hex"])[:2], "big")


def select_view(source: list[dict], selected_indices: set[int],
                suppressed_indices: set[int] | None = None) -> list[dict]:
    """Source-preserving selector. No value or time reconstruction permitted."""
    suppressed_indices = suppressed_indices or set()
    known = {p["index"] for p in source}
    need(selected_indices <= known, "selection refers to unknown source packets")
    need(suppressed_indices <= selected_indices, "omission not in selected packets")
    return [copy.deepcopy(p) for p in source
            if p["index"] in selected_indices - suppressed_indices]


def checked_view(ev, source: list[dict], chosen: list[dict],
                 selected_indices: set[int], omitted: set[int],
                 start: float, end: float) -> None:
    """Validate exact projection and per-window timestamp semantics before assess."""
    need(len(source) > 0 and [p["index"] for p in source] == list(range(len(source))),
         "full source capture is not contiguous")
    ev.check_observations(source)
    expected = select_view(source, selected_indices, omitted)
    need(chosen == expected, "view differs from its declared source projection")
    ev.check_timeline_and_obt(ev.check_observations(chosen), start, end)
    need(abs(end-start-ev.WINDOW_S) < 0.01, "invalid observation window")
    chosen_post = {p["index"] for p in chosen if p["phase"] == "post_fault_observation"}
    need(bool(chosen_post), "selected window empty")
    need(all(start-1e-6 <= p["sim_time_s"] <= end+1e-6
             for p in chosen if p["phase"] == "post_fault_observation"),
         "window contains observations from another time")


def assess_view(ev, source: list[dict], chosen: list[dict],
                selected: set[int], omissions: set[int],
                start: float, end: float, link_health: dict) -> dict:
    checked_view(ev, source, chosen, selected, omissions, start, end)
    check_link_counters(ev, link_health, len(source))
    need(link_health.get("healthy") is True, "producer link not healthy")
    return ev.blind_assessment_subprocess(
        ev.admitted_envelope(chosen, start, end, link_health)
    )


def cplus_request(first_result: dict, core: dict, t: float, ev) -> dict:
    """A PoC-local request, implemented by a read-only native TC; no SAFE exit."""
    criteria = first_result["criteria"]
    need(first_result["verdict"] == "INDETERMINATE" and
         criteria["thermal_clearance"]["state"] == "UNKNOWN" and
         criteria["safe_entry"]["state"] == "SATISFIED" and
         criteria["safe_mode_observation"]["state"] == "SATISFIED" and
         criteria["capture_coverage"]["state"] == "UNKNOWN",
         "first assessment does not justify this narrowly scoped request")
    return {
        "kind": "g1.story_local_observation_request",
        "reason": "insufficient first-window HK1 coverage (not a producer TM-drop claim)",
        "source_verdict": "INDETERMINATE",
        "source_assessment_sha256": digest_bytes(as_json(first_result)),
        "source_core_input_set_sha256": core["core_input_set_sha256"],
        "requested_at_sim_time_s": t,
        "core_entity": "telemetry:obc.temperature_raw",
        "native_observation": "TM(3,25) HK1; verify HK3 SAFE in same new window",
        "policy_owner": "PoC experimental-v0.4; not OrbitFabric Core",
        "fresh_window_s": ev.WINDOW_S,
        "required_hk1": ev.MIN_SAMPLES,
        "required_hk3": ev.MIN_SAMPLES,
        "window_rule": "new independent window; no backfill of earlier absent TM",
        "action_scope": "isolated host-SIL read-only TC(20,3), then passive fresh observation; no state-changing TC",
    }


def rev(path: Path) -> str:
    return subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True
    ).strip()


def check_pinned_sil(gf: Path, ev, build_manifest: Path) -> dict:
    """G1 review delta: new SVF pin and identical OpenOBSW Release binary."""
    from r0_build_identity import verify_build_record

    svf = gf / "upstream/opensvf"
    obsw = gf / "upstream/openobsw"
    a, b = rev(svf), rev(obsw)
    need(a == SVF14_PIN and b == ev.OBSW_PIN,
         f"unqualified upstream pins: openSVF={a} openOBSW={b}")
    record = verify_build_record(gf, build_manifest,
                                 expected_svf=SVF14_PIN, expected_obsw=ev.OBSW_PIN)
    need(record["simulator"]["sha256"] == REQUIRED_SIM_SHA, "OpenOBSW Release binary differs from independently reproduced identity")
    return {"opensvf": a, "openobsw": b,
            "simulator_sha256": record["simulator"]["sha256"],
            "build_record_sha256": file_digest(build_manifest),
            "source_identity_basis": "pinned_git_commits_plus_exact_reproduced_release_binary",
            "original_2026_11_26_simulator_sha256": ev.SIMULATOR_SHA256}


def run_live(gf: Path, core_dir: Path, evaluator_path: Path, out_dir: Path, build_manifest: Path,
             bindings: BoundRuntime, artifact_digest: str, guard_receipt_digest: str) -> None:
    """Drive live SIL and assess during one simulator lifecycle."""
    ev = load_evaluator(evaluator_path)
    core = admit_core(core_dir, ev)
    core['entity_binding'] = {b['source']['domain'] + ':' + b['source']['id']:
                              {'target': b['target'], 'observation': b['observation']}
                              for b in bindings.doc['bindings']}
    pins = check_pinned_sil(gf, ev, build_manifest)
    need(not out_dir.exists() or not any(out_dir.iterdir()),
         "output directory must be new or empty (avoid overwriting evidence)")

    os.environ["OBSW_SIM"] = str(gf / "upstream/opensvf/bin/obsw_sim")
    sys.path.insert(0, str(gf / "upstream/opensvf/tests/system"))
    from test_obsw_alignment import (
        ThermalHarness, _s1_failures, DT,
        OBC_TEMPERATURE_PARAM, HARD_LIMIT_RAW, FAULT_RAW,
        TEMPERATURE_SOFT_LIMIT, TEMPERATURE_HARD_LIMIT, SAFE_MODE_ENTRY,
        NOMINAL_ENTRY, SEVERITY_HIGH,
    )
    from svf.models.dhs.obc import MODE_NOMINAL, MODE_SAFE
    from svf.models.dhs.obc_thermal import NOMINAL_RAW
    from svf.pus.services.s12_monitoring import PusService12

    need(DT == 0.1, "G1 frozen cadence requires DT=0.1 s")
    need(HARD_LIMIT_RAW == ev.LIMIT_RAW == bindings.hard_limit_raw and
         OBC_TEMPERATURE_PARAM == bindings.temperature_parameter_id and
         TEMPERATURE_HARD_LIMIT == bindings.hard_event_id and
         SAFE_MODE_ENTRY == bindings.safe_entry_event_id and
         MODE_SAFE == ev.SAFE_MODE == bindings.safe_code and
         MODE_NOMINAL == bindings.nominal_code and
         int(NOMINAL_RAW) < bindings.hard_limit_raw < FAULT_RAW and
         SEVERITY_HIGH == bindings.high_severity_subtype,
         "OpenSVF source baseline differs from Adapter/Core/frozen evaluator")

    run_id = "g1-cplus-" + uuid.uuid4().hex[:12]
    started_at = datetime.now(timezone.utc).isoformat()
    h = ThermalHarness()
    observations: list[dict] = []
    phase = {"name": "initialization"}
    interventions: list[dict] = []
    started = False
    stimulus = []
    store = h.adapter._store  # pinned ThermalHarness fixture dependency, not public adapter API
    need(store is not None, 'fixture ParameterStore unavailable')
    unsubscribers = []
    for name in ('dhs.obc_thermal.temperature_raw', 'dhs.obc_thermal.status'):
        def record(entry, key=name):
            stimulus.append({'parameter': key, 'sim_time_s': entry.t,
                             'value': entry.value, 'model_id': entry.model_id})
        unsubscribers.append(store.subscribe(name, record))
    try:
        def capture(packet, sim_time):
            observations.append({
                "index": len(observations), "phase": phase["name"],
                "sim_time_s": sim_time, "obt_seconds": packet.timestamp,
                "apid": packet.apid, "sequence_count": packet.sequence_count,
                "service": packet.service, "subservice": packet.subservice,
                "app_data_hex": packet.app_data.hex(),
            })

        h.adapter.add_tm_listener(capture)
        h.adapter.initialise()
        started = True
        process = getattr(h.adapter, "_proc", None)
        need(process is not None, "host simulator process not accessible")
        pid = getattr(process, "pid", None)
        need(isinstance(pid, int) and pid > 0, "host simulator PID unavailable")

        phase["name"] = "nominal_setup"
        set_nominal_at_obt(h, 100, bindings.nominal_code)
        phase["name"] = "monitor_configuration"
        interventions.append({"action": "configure_s12_high_limit", "sim_time_s": h.t,
                              "threshold_raw": bindings.hard_limit_raw,
                              "adapter_parameter_id": bindings.temperature_parameter_id,
                              "adapter_event_id": bindings.hard_event_id})
        h.tc(12, 3, PusService12.build_add(
            *bindings.s12_build_args(FAULT_RAW, bindings.hard_event_id),
            tc_apid=0x010,
        ).app_data)
        h.run(20)
        baseline = h.take()
        need(not _s1_failures(baseline) and
             not bindings.events(baseline, bindings.thermal) and
             set(bindings.temperatures(baseline)) == {int(NOMINAL_RAW)} and
             set(bindings.modes(baseline)) == {bindings.nominal_code},
             "baseline nominal monitoring did not match")

        phase["name"] = "fault_activation"
        interventions.append({"action": "inject_stuck_thermal_fault", "sim_time_s": h.t,
                              "raw": FAULT_RAW})
        h.stick(FAULT_RAW)
        h.run(15)
        fault = h.take()
        events = bindings.events(fault, bindings.thermal)
        need(len(events) == 1 and struct.unpack_from(">f", events[0], 2)[0] == FAULT_RAW
             and len(bindings.events(fault, bindings.safe_entry)) == 1
             and bindings.modes(fault)[-1] == bindings.safe_code
             and bindings.temperatures(fault)[-1] == int(FAULT_RAW),
             "hard-limit fault entry did not match")

        phase["name"] = "post_fault_observation"
        interventions.append({"action": "clear_thermal_fault", "sim_time_s": h.t})
        h.faults.clear()
        pre_count = len(observations)
        start1 = h.t
        h.run(50)
        post1 = h.take()
        end1 = h.t
        full1 = copy.deepcopy(observations)
        w1 = set(range(pre_count, len(full1)))
        bindings.assert_window_hk(full1, w1, int(NOMINAL_RAW), bindings.safe_code, ev.MIN_SAMPLES)
        need(bindings.modes(post1) and set(bindings.modes(post1)) == {bindings.safe_code} and
             not any(event_id(p) in (0x0004, NOMINAL_ENTRY) for p in full1 if p['index'] in w1) and
             not bindings.events(post1, bindings.thermal), "first window not stable in SAFE")
        link1 = h.adapter.link_health().to_dict()
        need(h.adapter._proc is process and h.adapter.link_health().obsw_exit_status is None, "simulator restarted/stopped")

        hk1_indices = [p["index"] for p in full1
                       if p["index"] in w1 and bindings.is_temperature_hk(p)]
        need(len(hk1_indices) == ev.MIN_SAMPLES, "first window HK1 unexpected")
        omitted = set(hk1_indices[2:])
        need(len(omitted) == 3, "first-window projection should omit precisely three HK1")
        select1 = set(range(len(full1)))
        retained1 = select_view(full1, select1, omitted)
        first = assess_view(ev, full1, retained1, select1, omitted,
                            start1, end1, link1)
        need(first["verdict"] == "INDETERMINATE" and
             first["observed"]["post_hk1_raw"] == [int(NOMINAL_RAW)]*2 and
             len(first["observed"]["post_hk3_modes"]) == ev.MIN_SAMPLES,
             "first assessment not the specified incomplete observation case")
        s3_first_source = inspect_s3([p for p in full1 if p['index'] in w1])
        s3_first_retained = inspect_s3([p for p in retained1 if p['index'] in w1])
        need(s3_first_source['status'] == 'CONTIGUOUS_OBSERVED_SPAN',
             'first source S3 span is not contiguous')
        expected_counts = [p['sequence_count'] for p in full1 if p['index'] in omitted]
        need(s3_first_retained['status'] == 'GAPS_OBSERVED' and
             s3_first_retained['missing_counts'] == expected_counts,
             'retained S3 gaps do not match deliberate HK1 omissions')
        request = cplus_request(first, core, h.t, ev)
        request['s3_coverage'] = s3_first_retained

        # First assessment and request have already occurred. Continue the SAME
        # process, fault remains cleared, OBC remains in SAFE.
        need(abs(h.t - end1) < 1e-6, "simulation advanced during assessment")
        need(h.adapter._proc is process and h.adapter.link_health().obsw_exit_status is None, "simulator continuity lost")
        # Keep the frozen phase vocabulary; record this distinct interval by indices.
        phase['name'] = 'post_fault_observation'
        request_start = h.t
        request_begin_index = len(observations)
        link_before_request = h.adapter.link_health().to_dict()
        check_link_counters(ev, link_before_request, len(observations))
        seq = h.tc(20, 3, struct.pack('>H', bindings.temperature_parameter_id))
        h.run(10)  # isolated one-second interval; passive windows exclude it
        h.take()
        request_end = h.t
        request_indices = set(range(request_begin_index, len(observations)))
        request_rows = [p for p in observations if p['index'] in request_indices]
        native_response = correlate_read_only(request_rows, seq,
                         bindings.temperature_parameter_id, int(NOMINAL_RAW))
        link_after_request = h.adapter.link_health().to_dict()
        check_link_counters(ev, link_after_request, len(observations))
        need(link_after_request['healthy'] and all(link_after_request[k] == link_before_request[k] + 1
              for k in ('tc_sent', 'tc_accepted', 'tc_completed')) and
             link_after_request['tc_rejected'] == link_before_request['tc_rejected'],
             'isolated request link counters disagree with correlated responses')
        request['native_response'] = native_response
        request['request_interval'] = {'start_sim_time_s': request_start,
                                       'end_sim_time_s': request_end,
                                       'original_packet_indices': sorted(request_indices)}
        interventions.append({'action': 'read_only_reobservation', 'sim_time_s': request_start,
                              'tc_sequence_count': seq, 'parameter_id': bindings.temperature_parameter_id})
        phase['name'] = 'post_fault_observation'
        start2 = h.t
        w2_begin_index = len(observations)
        h.run(50)
        post2 = h.take()
        end2 = h.t
        full2 = copy.deepcopy(observations)
        w2 = set(range(w2_begin_index, len(full2)))
        need(full2[:len(full1)] == full1, "source prefix altered after reacquisition")
        need(abs(start2 - request_end) < 1e-6 and abs(request_start - end1) < 1e-6 and abs(end2-start2-ev.WINDOW_S) < 0.01,
             "re-observation is not the complete five-second window after the isolated request")
        need(h.adapter._proc is process and h.adapter.link_health().obsw_exit_status is None,
             "second window was not the same live simulator process")
        bindings.assert_window_hk(full2, w2, int(NOMINAL_RAW), bindings.safe_code, ev.MIN_SAMPLES)
        need(not bindings.events(post2, bindings.thermal) and
             not any(event_id(p) in (0x0004, NOMINAL_ENTRY) for p in full2 if p['index'] in w2) and
             h.adapter.link_health().mode_changes[-1][1] == bindings.safe_code,
             "second window includes recurrence/SAFE exit")
        link2 = h.adapter.link_health().to_dict()

        # Explicitly omit the original first-window interval from this *new*
        # assessment view; preserve its entire packet history in the full source.
        pre = {p["index"] for p in full2 if p["index"] < pre_count}
        select2 = pre | w2
        view2 = select_view(full2, select2)
        s3_second = inspect_s3([p for p in view2 if p['index'] in w2])
        need(s3_second['status'] == 'CONTIGUOUS_OBSERVED_SPAN',
             'fresh S3 span is not contiguous')
        second = assess_view(ev, full2, view2, select2, set(),
                             start2, end2, link2)
        need(second["verdict"] == "ADMISSIBLE" and
             len(second["observed"]["post_hk1_raw"]) == ev.MIN_SAMPLES and
             len(second["observed"]["post_hk3_modes"]) == ev.MIN_SAMPLES,
             "fresh window did not establish bounded thermal clearance")

        continuous_events = check_post_clear_events(full2[pre_count:], bindings.hard_event_id)
        continuous_s3 = inspect_s3(full2[pre_count:])
        need(continuous_s3['status'] == 'CONTIGUOUS_OBSERVED_SPAN',
             'post-clear source S3 span is not contiguous')
        need(link1["healthy"] and link2["healthy"], "link reported unhealthy")
        stimulus_summary = check_stimulus(stimulus, start1, end2, int(NOMINAL_RAW), DT)
        need(check_pinned_sil(gf, ev, build_manifest) == pins, 'simulator build identity changed')
        need(h.adapter._proc is process and h.adapter.link_health().obsw_exit_status is None,
             "simulator was not continuously alive at final assessment")
    finally:
        for unsubscribe in unsubscribers:
            unsubscribe()
        if started:
            h.adapter.teardown()

    source = {
        "experiment": "G1_CPLUS_CONTINUOUS_SIL", "capture_kind": "PARSED_TM",
        "run_id": run_id, "started_at_utc": started_at,
        "source_revisions": {"openobsw": pins["openobsw"], "opensvf": pins["opensvf"]},
        "simulator_sha256": pins["simulator_sha256"],
        "reader_build_provenance": {"build_record_sha256": pins["build_record_sha256"],
             "basis": pins["source_identity_basis"],
             "historical_simulator_sha256": pins["original_2026_11_26_simulator_sha256"]},
        "simulator_pid_during_run": pid, "simulator_lifecycle": "one initialize, two passive windows and one isolated request, one teardown",
        "live_binding_source": {"operation": "existing_target_bindings",
            "adapter_artifact_sha256": artifact_digest,
            "official_release_guard_sha256": guard_receipt_digest,
             "binding_admission_scope": "PoC-local SVF14 delta using unchanged released guard and sealed oracle reference",
            "s12_parameter_id_from_adapter": bindings.temperature_parameter_id,
            "s12_hard_limit_from_adapter": bindings.hard_limit_raw,
            "s12_event_id_from_adapter": bindings.hard_event_id,
            "native_safe_code_from_adapter": bindings.safe_code},
        "interventions": interventions, "observations": full2,
        "stimulus_parameter_store_writes": stimulus,
        "stimulus_summary": stimulus_summary,
        "stimulus_scope": "simulation ParameterStore writes, not independently captured wire frames or fresh onboard measurements",
        "observation_request_interval": request['request_interval'],
        "link_health_before_request": link_before_request,
        "link_health_after_request": link_after_request,
        "link_health_at_first_assessment": link1,
        "link_health_at_second_assessment": link2,
        "windows": {
            "first": {"start_sim_time_s": start1, "end_sim_time_s": end1,
                      "original_packet_indices": sorted(w1)},
            "second": {"start_sim_time_s": start2, "end_sim_time_s": end2,
                       "original_packet_indices": sorted(w2)},
        },
    }
    check_recorded_health(source)
    source_digest = digest_bytes(as_json(source))
    view_one = {
        "kind": "g1.story_local_assessment_projection",
        "run_id": run_id, "source_sha256": source_digest,
        "window": {"start_sim_time_s": start1, "end_sim_time_s": end1},
        "omitted_source_indices": sorted(omitted),
        "method": "deliberate_post_capture_HK1_omission_only",
        "observations": retained1,
    }
    view_two = {
        "kind": "g1.story_local_assessment_projection",
        "run_id": run_id, "source_sha256": source_digest,
        "window": {"start_sim_time_s": start2, "end_sim_time_s": end2},
        "omitted_source_indices": sorted(w1 | request_indices),
        "method": "fresh_window_selection_excludes_first_and_request_intervals",
        "observations": view2,
    }
    assessments = {
        "experiment": "G1_CPLUS_CONTINUOUS_SIL",
        "status": "LOCAL_EXECUTED_CANDIDATE",
        "run_id": run_id, "core": core, "evaluator": "experimental-v0.4 (frozen)",
        "first": first, "observation_request": request, "second": second,
        "s3_coverage": {"first_source": s3_first_source, "first_retained": s3_first_retained,
                        "second_fresh": s3_second, "post_clear_source": continuous_s3},
        "post_clear_s5": continuous_events,
        "assessment_intervals": {"first": [start1, end1], "second": [start2, end2],
                                 "second_offset_from_clear_s": start2 - start1},
        "live_binding_artifact_sha256": artifact_digest,
        "first_verdict_unchanged": True,
        "bounded_conclusion": "Only thermal five-second assessment; RC-03 partial, RC-04 not demonstrated",
        "not_claimed": ["full spacecraft readiness", "SAFE->NOMINAL authorization",
                        "historical telemetry reconstruction", "authenticated producer custody",
                        "physical telemetry drop"],
    }
    docs = [
        "# G1 C+ - one process, two observation windows", "",
        "**Status:** local host-SIL candidate; independent review pending.",
        f"Run: `{run_id}`; Simulator PID during run: `{pid}` (one process).",
        f"Core Input Set SHA-256: `{core['core_input_set_sha256']}`.",
        f"openSVF `{pins['opensvf']}`; openOBSW `{pins['openobsw']}`.", "",
        "| | First retained window | Second fresh window |", "|---|---|---|",
        f"| Simulated interval (s) | {start1:.1f}-{end1:.1f} | {start2:.1f}-{end2:.1f} |",
        f"| Retained HK1 | {len(first['observed']['post_hk1_raw'])} of 5 | {len(second['observed']['post_hk1_raw'])} of 5 |",
        f"| HK3 SAFE | {len(first['observed']['post_hk3_modes'])} of 5 | {len(second['observed']['post_hk3_modes'])} of 5 |",
        f"| Frozen v0.4 verdict | `{first['verdict']}` | `{second['verdict']}` |", "",
        "First assessment was completed before fresh acquisition; the observation request",
        "was produced from its admitted UNKNOWN coverage criteria. Original omitted",
        f"HK1 packet indices: `{sorted(omitted)}`; these were not reconstructed.",
        "All five first-window HK1 reports were captured; three were omitted only in the retained view.",
        "A read-only TC(20,3) was sent between the two passive windows; exact S1 replies and TM(20,2) were correlated.",
        "TM(20,2) reports the same held onboard parameter slot as HK1, not a second temperature source.",
        "OpenSVF LinkHealth.tc_syncs_missed: 0 at both assessments and before/after the request.",
        "The second view retains initial fault-entry TM but uses **only new** post-fault",
        "HK from the second window. The full source capture retains both intervals.", "",
        "The second verdict applies only to the **later interval**. It does not",
        "revise the first verdict or prove unobserved recurrence absence.",
        "RC-03 remains partial and RC-04 not demonstrated. No SAFE exit command.", "",
        "Evidence manifests are unsigned SHA-256 checksums, **not** authenticated custody.",
    ]
    payloads = {
        "g1-cplus-full-capture.json": as_json(source),
        "g1-cplus-first-retained.json": as_json(view_one),
        "g1-cplus-second-fresh.json": as_json(view_two),
        "g1-cplus-assessments.json": as_json(assessments),
        "G1_CPLUS_REPORT.md": ("\n".join(docs) + "\n").encode("utf-8"),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    for filename, contents in payloads.items():
        (out_dir / filename).write_bytes(contents)
    checksums = [f"{digest_bytes(contents)}  {filename}" for filename, contents in sorted(payloads.items())]
    (out_dir / "g1-cplus.sha256").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    print("G1 C+ CONTINUOUS HOST-SIL: PASS")
    print(f"One simulator process PID {pid}; windows {start1:.1f}-{end1:.1f} and {start2:.1f}-{end2:.1f}s")
    print(f"First: {first['verdict']} | HK1={len(first['observed']['post_hk1_raw'])} | HK3={len(first['observed']['post_hk3_modes'])}")
    print(f"Second: {second['verdict']} | HK1={len(second['observed']['post_hk1_raw'])} | HK3={len(second['observed']['post_hk3_modes'])}")
    print(f"Evidence: {out_dir}")


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gf", type=Path, required=True, help="existing G1 greenfield workspace")
    parser.add_argument("--core-dir", type=Path, required=True, help="real Core integration input set")
    parser.add_argument("--evaluator", type=Path, default=Path(__file__).resolve().parents[2] / "g1_offline_evaluator_v0_4.py")
    parser.add_argument("--out", type=Path, required=True, help="new, empty output directory")
    parser.add_argument("--build-record", type=Path, required=True, help="identity of this locally built simulator")
    parser.add_argument("--guard-receipt", type=Path, required=True)
    parser.add_argument("--integration-result", type=Path, required=True)
    parser.add_argument("--bindings", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--core-manifest", type=Path, required=True)
    parser.add_argument("--openobsw", type=Path, required=True)
    parser.add_argument("--opensvf", type=Path, required=True)
    args = parser.parse_args()
    try:
        binding_path = args.bindings.resolve()
        need(args.openobsw.resolve() == (args.gf.resolve() / 'upstream/openobsw').resolve() and
             args.opensvf.resolve() == (args.gf.resolve() / 'upstream/opensvf').resolve(),
             'binding source roots differ from live native source roots')
        admit_release_guard(args.guard_receipt.resolve(), args.integration_result.resolve(), binding_path)
        bound = BoundRuntime.from_receipt(
            result_path=args.integration_result.resolve(), artifact_path=binding_path,
            core_manifest=args.core_manifest.resolve(), profile_path=args.profile.resolve(),
            obsw=args.openobsw.resolve(), svf=args.opensvf.resolve())
        need(args.core_manifest.resolve() == (args.core_dir.resolve() / 'integration_input_manifest.json'),
             'runner core input and adapter-proven core manifest differ')
        run_live(args.gf.resolve(), args.core_dir.resolve(), args.evaluator.resolve(), args.out.resolve(),
                 args.build_record.resolve(), bound, file_digest(binding_path), file_digest(args.guard_receipt.resolve()))
    except (ValueError, AssertionError, RuntimeError, FileNotFoundError,
            OSError, subprocess.CalledProcessError) as exc:
        print(f"G1 C+ NOT QUALIFIED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    cli()
