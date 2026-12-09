#!/usr/bin/env python3
"""R1-05A generic native TM observation decoder driven by installed Adapter artifacts.

This file is PoC-side consumer code. It is not a new adapter operation, a flight
telemetry parser, an evidence-custody scheme or a SAFE-exit authority. The
adapter owns only binding resolution; openSVF owns PUS parsing and host-SIL.

Caution: the inputs are *parsed* PUS TM records, not original wire bytes.
This code independently extracts SRDB fields from their application-data hex
using only adapter-produced binding metadata. Frozen v0.4 verdicts are not
changed; G1-specific comparison belongs to r105_g1_assessment.py.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from pathlib import Path
from typing import Any

DIGEST = re.compile(r"^[0-9a-f]{64}$")
TYPES = {"uint8": (1, False), "uint16": (2, False), "uint32": (4, False),
         "int8": (1, True), "int16": (2, True), "int32": (4, True),
         "float32": (4, None)}


class AdmissionError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AdmissionError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    require(path.is_file(), f"missing JSON: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise AdmissionError(f"unreadable JSON {path}: {exc}") from exc
    require(isinstance(data, dict), f"JSON root must be object: {path}")
    return data


def check_sha(value: Any, label: str) -> None:
    require(isinstance(value, str) and DIGEST.fullmatch(value) is not None, f"invalid digest {label}")


def verify_adapter_receipt(*, result_path: Path, artifact_path: Path,
                           core_manifest: Path, profile_path: Path,
                           obsw: Path, svf: Path) -> dict[str, Any]:
    """Check result/manifest cross-link, profile, Core input, and native source pins.

    This is not a digital signature: a malicious actor controlling all inputs
    can regenerate local SHA256s. Provenance is local developer-lab only.
    """
    result, doc, core = read_json(result_path), read_json(artifact_path), read_json(core_manifest)
    require(result.get("kind") == "orbitfabric.integration_result" and
            result.get("result") == "succeeded", "adapter operation not successful")
    require(result.get("operation") == {"id": "existing_target_bindings"},
            "wrong adapter operation")
    require(result.get("adapter", {}).get("version") == "0.1.2",
            "expected official adapter version 0.1.2")
    require(result.get("inputs", {}).get("operation_inputs") == [],
            "unexpected operation inputs")
    artifacts = result.get("artifacts")
    require(isinstance(artifacts, list) and len(artifacts) == 1,
            "expected one adapter artifact")
    a = artifacts[0]
    require(a.get("id") == "binding.existing_native_targets" and
            a.get("path") == "existing_target_bindings.json" and a.get("status") == "generated",
            "incorrect binding artifact declaration")
    require(artifact_path.name == a["path"] and artifact_path.parent == result_path.parent,
            "artifact must be alongside the matching Integration Result")
    check_sha(a.get("sha256"), "artifact")
    require(sha256(artifact_path) == a["sha256"], "adapter artifact digest mismatch")
    require(doc.get("kind") == "orbitfabric.openobsw_opensvf.existing_target_binding" and
            doc.get("result") == "existing_native_targets_resolved" and
            doc.get("no_new_allocations") is True,
            "unexpected binding document identity or allocation policy")
    require(doc.get("mission") == core.get("mission"), "Core/adapter mission mismatch")
    require(core.get("load_result") == "loaded" and core.get("lint_result") == "passed",
            "Core source must be loaded and lint PASS")
    s = doc.get("sources")
    require(isinstance(s, dict), "adapter source provenance absent")
    for key in ("core_manifest_sha256", "core_input_set_sha256", "profile_sha256",
                "openobsw_commit", "opensvf_commit", "adapter_operation_sha256",
                "adapter_resolver_sha256", "profile_schema_sha256"):
        require(isinstance(s.get(key), str), f"source provenance missing: {key}")
    require(s["core_manifest_sha256"] == sha256(core_manifest), "Core manifest digest mismatch")
    require(s["core_input_set_sha256"] == core.get("input_set_sha256") and
            s["core_input_set_sha256"] == result.get("inputs", {}).get("core_input_set", {}).get("sha256"),
            "Core Input Set identity mismatch")
    require(s["profile_sha256"] == sha256(profile_path) and
            s["profile_sha256"] == result.get("inputs", {}).get("profile", {}).get("sha256"),
            "profile provenance mismatch")
    require(doc.get("profile", {}).get("id") == result["inputs"]["profile"].get("id"),
            "profile identity mismatch")
    # The source-checkout pin is asserted against the exact upstream git metadata.
    import subprocess
    for root, key in ((obsw, "openobsw_commit"), (svf, "opensvf_commit")):
        require(root.is_dir(), f"missing upstream tree: {root}")
        head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
        require(head == s[key], f"upstream source pin mismatch: {key}")
        changed = subprocess.check_output(["git", "-C", str(root), "status", "--porcelain=v1", "--untracked-files=no"], text=True).strip()
        require(not changed, f"upstream tracked files changed: {key}")
    native_sha = s.get("native_yaml_sha256")
    require(isinstance(native_sha, dict) and set(native_sha) == {"parameters", "hk_sets", "events"},
            "native SRDB digest table incomplete")
    for name in native_sha:
        path = obsw / "srdb" / "data" / f"{name}.yaml"
        check_sha(native_sha[name], f"srdb/{name}")
        require(sha256(path) == native_sha[name], f"native SRDB drift: {name}")
    mappings = result.get("mappings")
    bindings = doc.get("bindings")
    require(isinstance(bindings, list) and len(bindings) > 0 and isinstance(mappings, list)
            and len(mappings) == len(bindings), "mapping record count mismatch")
    mapping_ids = {m.get("id") for m in mappings}
    require(len(mapping_ids) == len(mappings), "duplicate Integration Result mapping IDs")
    source_keys = set()
    target_keys = set()
    for b in bindings:
        src, tgt = b.get("source"), b.get("target")
        require(isinstance(src, dict) and isinstance(tgt, dict), "invalid binding source/target")
        sid = (src.get("domain"), src.get("id"))
        tid = (tgt.get("domain"), tgt.get("id"))
        require(sid not in source_keys and tid not in target_keys, "duplicate mapping identities")
        source_keys.add(sid);target_keys.add(tid)
        mid = "mapping." + b.get("binding_id", "")
        require(mid in mapping_ids, "missing corresponding Integration Result mapping")
        require(b.get("disposition") == "reuse_existing_read_only", "not read-only reuse")
        mm = next(m for m in mappings if m.get("id") == mid)
        require(mm.get("sources") == [src] and mm.get("profile_bindings") == [b["binding_id"]],
                f"mapping source drift: {mid}")
        require(mm.get("targets") == [{"namespace": "obsw-srdb", "kind": tgt["domain"], "id": tgt["name"]}],
                f"mapping target drift: {mid}")
    return doc


def _get_field(blob: bytes, typ: str, offset: int, width: int) -> int | float:
    require(typ in TYPES, f"unsupported decoder raw_type: {typ}")
    size, signed = TYPES[typ]
    require(size == width and isinstance(offset, int) and not isinstance(offset, bool)
            and offset >= 1 and len(blob) >= offset+width, "invalid decoder offset / TM truncation")
    chunk = blob[offset:offset+width]
    if signed is None:
        value = struct.unpack(">f", chunk)[0]
        require(math.isfinite(value), "non-finite float32 TM value")
        return value
    return int.from_bytes(chunk, "big", signed=signed)


def decode_tm(observations: list[dict[str, Any]], doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Decode only matched PUS TM payloads from the resolved adapter binding set.

    Unlike a gate-only integration, observation values and offsets are actually
    computed from binding metadata. No hardcoded HK SID, offset or event IDs.
    """
    bindings = doc.get("bindings", [])
    require(isinstance(bindings, list) and bool(bindings), "no adapter bindings")
    result: list[dict[str, Any]] = []
    indices: set[int] = set()
    for row in observations:
        require(isinstance(row, dict), "invalid TM record")
        idx = row.get("index")
        require(type(idx) is int and idx not in indices, "duplicate/invalid packet index")
        indices.add(idx)
        try:
            blob = bytes.fromhex(row["app_data_hex"])
        except (ValueError, KeyError, TypeError) as exc:
            raise AdmissionError(f"invalid TM application bytes: {idx}") from exc
        service, sub = row.get("service"), row.get("subservice")
        for binding in bindings:
            src, target, obs = binding["source"], binding["target"], binding["observation"]
            base = {"packet_index": idx, "phase": row.get("phase"),
                    "sim_time_s": row.get("sim_time_s"),
                    "binding_id": binding["binding_id"], "source": src, "target": target}
            if target["domain"] == "parameter":
                if (service, sub) != (obs["service"], obs["subservice"]):
                    continue
                if not blob:
                    raise AdmissionError(f"empty HK payload index {idx}")
                if blob[0] != obs["hk_sid"]:
                    continue
                raw = _get_field(blob, obs["raw_type"], obs["app_data_value_offset"], obs["width_bytes"])
                if "core_enum_to_native" in obs:
                    label_by_native = {int(value): key for key, value in obs["core_enum_to_native"].items()}
                    require(len(label_by_native) == len(obs["core_enum_to_native"]), "duplicate native enum code")
                    require(raw in label_by_native, f"unmapped enum code {raw}: {binding['binding_id']}")
                    rec = {**base, "representation": "enum", "native_code": raw,
                           "core_label": label_by_native[raw]}
                else:
                    slope = obs.get("native_engineering_slope")
                    intercept = obs.get("native_engineering_offset")
                    require(type(slope) in (float, int) and type(intercept) in (float, int),
                            "missing scalar conversion")
                    value = float(raw)*float(slope)+float(intercept)
                    require(math.isfinite(value), "non-finite engineering value")
                    rec = {**base, "representation": "scalar", "raw_value": raw,
                           "native_engineering_value": value,
                           "source_unit": obs["source_unit"],
                           "native_engineering_unit": obs["native_engineering_unit"]}
            elif target["domain"] == "event":
                if (service, sub) != (obs["service"], obs["subservice"]):
                    continue
                require(len(blob) >= 2, f"truncated S5 event payload: {idx}")
                if int.from_bytes(blob[:2], "big") != obs["event_id"]:
                    continue
                aux_types = obs.get("event_aux_types")
                require(isinstance(aux_types, list), "missing S5 auxiliary schema")
                offset = 2
                aux_decoded = []
                for typ in aux_types:
                    require(typ in TYPES, f"unsupported S5 aux type {typ}")
                    size = TYPES[typ][0]
                    aux_decoded.append(_get_field(blob, typ, offset, size))
                    offset += size
                require(len(blob) == offset, f"unmodeled S5 event payload bytes index {idx}")
                rec = {**base, "representation": "event", "event_id": obs["event_id"],
                       "severity": obs["severity"], "aux_values": aux_decoded}
            else:
                raise AdmissionError(f"unsupported target binding domain {target['domain']}")
            result.append(rec)
    return result


def encoded_json(doc: dict) -> bytes:
    return (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False)+"\n").encode("utf-8")
