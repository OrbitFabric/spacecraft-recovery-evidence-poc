#!/usr/bin/env python3
"""Presentation only. The existing reproduction script owns execution and verdicts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

READER = Path(__file__).resolve().parents[1]
FILES = {"g1-cplus-full-capture.json", "g1-cplus-assessments.json",
         "g1-cplus-first-retained.json", "g1-cplus-second-fresh.json", "G1_CPLUS_REPORT.md"}
DECODED = {"r105-adapter-decoded-observations.json", "R105_ADAPTER_DECODED_REPORT.md"}
WHEEL = "020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695"
DESC = "254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af"
PASS = "G1 Q1 LOCAL EXECUTION: PASS"
NATIVE_RELEASES = {
    "openobsw": ("openOBSW", "v0.20", "a4c56715cbf57e34d7812b71a4d5f32cf9285b18"),
    "opensvf": ("openSVF", "v1.3.0", "9bf3f3a29696f695a6406080ad4436cb4a5154fc"),
}


def native_release_label(name, revision):
    if name == "opensvf" and revision == "2379d071fd54e00a84397151f94fddbedb50d3a5":
        return "openSVF", "v1.4.0"
    display, version, commit = NATIVE_RELEASES.get(name, (name, None, None))
    return display, version if revision == commit else f"revision {revision[:12]}"



def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_manifest(root, name, expected):
    seen = set()
    for line in (root / name).read_text().splitlines():
        sha, filename = line.split("  ", 1)
        require(filename in expected and filename not in seen, "unexpected manifest member")
        require(digest(root / filename) == sha, f"checksum mismatch: {filename}")
        seen.add(filename)
    require(seen == expected, "incomplete evidence manifest")


def read_evidence(work):
    """Check local evidence linkage, not an independent experiment assessment."""
    out = work / "final-run"
    dec = out / "adapter-observation"
    check_manifest(out, "g1-cplus.sha256", FILES)
    check_manifest(dec, "r105-decoding.sha256", DECODED)
    full = load(out / "g1-cplus-full-capture.json")
    a = load(out / "g1-cplus-assessments.json")
    d = load(dec / "r105-adapter-decoded-observations.json")
    guard_path = work / "guard-receipt.json"
    guard = load(guard_path)
    acq = load(work / "acquisition.json")
    binding = work / "attempts/g1/existing_target_bindings.json"
    result = work / "attempts/g1/integration_result.json"
    svf14 = full["source_revisions"].get("opensvf") == "2379d071fd54e00a84397151f94fddbedb50d3a5"
    lane_ok = guard.get("poc_lane") == "g1-svf14-delta" if svf14 else guard.get("supported_lane") == "g1"
    require(guard["decision"] == "GUARDED_EXECUTION_PASS" and lane_ok
            and guard["operation"] == "existing_target_bindings" and guard["returncode"] == 0
            and guard["wheel_sha256"] == acq["wheel_sha256"] == WHEEL
            and guard["descriptor_sha256"] == acq["descriptor_sha256"] == DESC
            and acq["release_version"] == "0.1.2" and acq["provider_immutable"] is True,
            "official release receipt mismatch")
    require(digest(binding) == guard["binding_sha256"] == d["adapter_artifact_sha256"]
            == a["live_binding_artifact_sha256"] == full["live_binding_source"]["adapter_artifact_sha256"]
            and digest(result) == guard["result_sha256"] == d["adapter_integration_result_sha256"]
            and digest(guard_path) == full["live_binding_source"]["official_release_guard_sha256"],
            "adapter provenance mismatch")
    if svf14:
        sys.path.insert(0, str(READER / "tools"))
        from g1_reobservation import admit_release_guard
        from g1_svf14_contract import check_recorded_health
        admit_release_guard(guard_path, result, binding)
        check_recorded_health(full)
    require(full["run_id"] == a["run_id"] == d["run_id"] and
            digest(out / "g1-cplus-full-capture.json") == d["g1_capture_sha256"] and
            digest(out / "g1-cplus-assessments.json") == d["g1_assessments_sha256"] and
            d["result"] == "decoded_and_reconciled_with_frozen_v0.4", "run linkage mismatch")
    for name in ("first", "second"):
        w = next(w for w in d["windows"] if w["window"] == name)
        require(w["verdict_from_frozen_evaluator"] == a[name]["verdict"] and
                w["post_fault_temperature_raw"] == a[name]["observed"]["post_hk1_raw"] and
                w["post_fault_native_mode_codes"] == a[name]["observed"]["post_hk3_modes"],
                "display source disagrees with frozen assessor")
    return full, a, d, acq


class Display:
    def __init__(self, plain=False):
        self.rich = None
        if not plain and sys.stdout.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb":
            try:
                from rich.console import Console
                self.rich = Console(highlight=False, markup=False)
            except ImportError:
                pass
        self.color = not plain and sys.stdout.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb"

    def line(self, text="", style=None):
        if self.rich:
            self.rich.print(str(text), style=style, markup=False, highlight=False)
        elif self.color and style:
            colors = {"bold cyan":"1;36", "bold green":"1;32", "bold yellow":"1;33", "dim":"2", "bold":"1"}
            print(f"\033[{colors.get(style, '0')}m{text}\033[0m", flush=True)
        else:
            print(text, flush=True)

    def section(self, text):
        self.line()
        if self.rich:
            self.rich.rule(text, style="cyan", align="left")
        else:
            self.line(text, "bold cyan")

    def pair(self, name, value):
        self.line(f"  {name}: {value}")

    def coverage(self, label, count, goal):
        if self.rich:
            from rich.text import Text
            row = Text(f"  {label:<15} ")
            row.append("■ " * min(count, goal), style="green")
            row.append("□ " * max(0, goal-count), style="yellow")
            row.append(f" {count}/{goal}")
            self.rich.print(row)
        else:
            self.pair(label, f"[{'#' * min(count, goal)}{'.' * max(0, goal-count)}] {count}/{goal}")

    def verdict(self, value):
        style = "bold green" if value == "ADMISSIBLE" else "bold yellow"
        if self.rich:
            from rich.panel import Panel
            self.rich.print(Panel(value, border_style="green" if value == "ADMISSIBLE" else "yellow", expand=False))
        else:
            self.line(f"  [ {value} ]", style)


def render(work, replay=True, plain=False, log=None):
    f, a, d, acq = read_evidence(work)
    p = Display(plain)
    p.line("ORBITFABRIC  /  SAFE IS NOT READY", "bold cyan")
    p.line("A spacecraft recovery evidence experiment", "bold")
    p.line("OrbitFabric x openOBSW x openSVF", "dim")
    p.line("REPLAY | Recorded host-SIL evidence; no simulator executed now" if replay else
           "LIVE | Completed host-SIL run; observed results", "bold cyan")
    p.pair("Run", f["run_id"])
    p.section("01 / Engineering environment")
    p.pair("Mission", a["core"]["mission"]["id"])
    p.pair("OrbitFabric adapter", "Official release v" + acq["release_version"])
    for name, rev in f["source_revisions"].items():
        p.pair(*native_release_label(name, rev))
    p.pair("Core producer", a["core"]["core_version"])
    p.pair("Recovery assessment policy", "v0.4" if a["evaluator"] == "experimental-v0.4 (frozen)" else a["evaluator"])
    p.pair("Native simulator", "one continuous host-SIL process")
    p.pair("Resolved native targets", len(d["bindings_used"]))
    for b in d["bindings_used"]:
        p.line(f"    {b['source']['id']} -> {b['target']['name']} (0x{b['target']['id']:04X})", "dim")
    p.section("02 / Thermal anomaly")
    bind = next(b for b in d["bindings_used"] if b["source"]["id"] == "obc.temperature_raw")
    obs = bind["observation"]
    slope, offset = obs["native_engineering_slope"], obs["native_engineering_offset"]
    def degrees(raw):
        return f"{raw*slope+offset:g} degC ({raw:g} raw)"
    injected = next(i for i in f["interventions"] if i["action"] == "inject_stuck_thermal_fault")
    cleared = next(i for i in f["interventions"] if i["action"] == "clear_thermal_fault")
    limit = f["live_binding_source"]["s12_hard_limit_from_adapter"]
    p.pair("Hard limit", degrees(limit))
    p.pair(f"Fault applied at {injected['sim_time_s']:g} s", degrees(injected["raw"]))
    p.pair(f"Fault cleared at {cleared['sim_time_s']:g} s", degrees(f["stimulus_summary"]["thermal_raw"]))
    p.pair("Thermal hard-limit event", f"0x{f['live_binding_source']['s12_event_id_from_adapter']:04X}")
    p.pair("Observed SAFE-entry events", a["first"]["observed"]["safe_entry_event_count"])
    p.pair("Post-clear stimulus ticks", f["stimulus_summary"]["ticks"])
    p.line("  Stimulus = simulator input; telemetry = onboard observation.", "dim")
    request = a["observation_request"]
    for name, title, coverage in (("first", "03 / First evidence assessment", "first_retained"),
                                  ("second", "05 / Fresh evidence assessment", "second_fresh")):
        if name == "second":
            p.section("04 / Request additional evidence")
            n = request["native_response"]
            tc = n["tc"]
            ri = request["request_interval"]
            p.pair("Isolated interval", f"{ri['start_sim_time_s']:g} - {ri['end_sim_time_s']:g} s")
            p.pair("TX", f"TC({tc['service']},{tc['subservice']}) read-only; parameter 0x{tc['parameter_id']:04X}; seq {tc['sequence_count']}")
            for label, key in (("TM(1,1) Acceptance", "acceptance_packet_index"),
                               ("TM(20,2) Parameter report", "report_packet_index"),
                               ("TM(1,7) Completion", "completion_packet_index")):
                p.pair(label, f"correlated, packet #{n[key]}")
            p.pair("Onboard held value", degrees(n["raw_value_held"]))
            p.line("  Same held parameter slot as HK1; not a new independent sensor measurement.", "dim")
        p.section(title)
        start, end = a["assessment_intervals"][name]
        p.pair("Window", f"{start:g} - {end:g} s")
        w = next(w for w in d["windows"] if w["window"] == name)
        for label, values, goal in (("Thermal HK1", w["post_fault_temperature_raw"], request["required_hk1"]),
                                    ("Mode HK3", w["post_fault_core_mode_labels"], request["required_hk3"])):
            count = len(values)
            p.coverage(label, count, goal)
        p.pair("HK1 raw values", ", ".join(map(str, w["post_fault_temperature_raw"])))
        p.pair("HK3 modes", ", ".join(w["post_fault_core_mode_labels"]))
        c = a["s3_coverage"][coverage]
        p.pair("S3 observed span", c["status"])
        p.pair("Interior missing counts", ", ".join(map(str, c["missing_counts"])) or "none observed")
        p.verdict(a[name]["verdict"])
        if name == "first":
            p.line("  Controlled omissions in the retained view, not physical telemetry loss.", "dim")
        else:
            p.line("  Later window only; the earlier verdict is not revised.", "dim")
    p.section("06 / Experiment summary")
    p.pair("Post-clear parsed S5 events", len(a["post_clear_s5"]["observed_events"]))
    p.pair("Parsed TM", len(f["observations"]))
    p.pair("Reported TM drops", f["link_health_at_second_assessment"]["tm_dropped"])
    p.pair("TC syncs missed", f["link_health_at_second_assessment"].get("tc_syncs_missed", "not recorded by this baseline"))
    p.pair("Full parsed post-clear S3", a["s3_coverage"]["post_clear_source"]["status"])
    modes = [m for w in d["windows"] for m in w["post_fault_core_mode_labels"]]
    if modes and all(m == "SAFE" for m in modes):
        p.line("  All recorded mode observations in both assessment windows: SAFE.")
    p.line("  Assessment scope: thermal evidence in the individual five-second windows.")
    p.line("  Other spacecraft subsystems are outside this assessment.", "dim")
    p.line("  Not spacecraft readiness or SAFE-exit authority. No recovery command.", "bold yellow")
    p.line("  Host-SIL parsed telemetry; not authenticated wire-level evidence.", "dim")
    p.line()
    p.line("RECORDED EVIDENCE DISPLAYED" if replay else "EXPERIMENT COMPLETED SUCCESSFULLY", "bold green")
    p.line("Explore your results", "bold cyan")
    p.pair("Evidence", work / "final-run")
    p.pair("Experiment report", work / "final-run/G1_CPLUS_REPORT.md")
    if log:
        p.pair("Technical log", log)
    p.line()
    p.line("SAFE is a state. Readiness requires evidence.", "bold cyan")
    p.line("OrbitFabric x openOBSW x openSVF", "dim")


class Progress:
    def __init__(self, verbose, plain):
        self.verbose = verbose
        self.transient = not verbose and not plain and sys.stdout.isatty() and os.getenv("TERM") != "dumb" and not os.getenv("NO_COLOR")
        self.last = None

    def update(self, label):
        if self.verbose or label == self.last:
            return
        self.last = label
        if self.transient:
            # Keep the entire preparation status on one terminal line.
            print("\r\033[2K" + label, end="", flush=True)
        else:
            print(label, flush=True)

    def clear(self):
        if self.transient:
            print("\r\033[2K", end="", flush=True)
        self.last = None


def execute(work, log_path, verbose, plain):
    require(not work.exists(), f"work root exists; use --replay or a new path: {work}")
    env = dict(os.environ, G1_WORK_ROOT=str(work), PYTHONUNBUFFERED="1")
    progress = Progress(verbose, plain)
    stages = [("--offline", "Checking reference project...", "G1 CONSOLIDATED OFFLINE: PASS"),
              ("--prepare", "Installing pinned environment...", "G1 PREPARATION: PASS"),
              ("--live", "Executing continuous host-SIL experiment...", PASS)]
    labels = [("Building C object", "Building native openOBSW simulator..."),
              ("R0 BUILD IDENTITY: WRITTEN", "Validating Mission Model and acquiring adapter..."),
              ("G1 CATALOG ACQUISITION: PASS", "Installing official adapter..."),
              ("G1 OFFICIAL PRODUCT INSTALL: PASS", "Resolving native semantic bindings...")]
    with log_path.open("x", encoding="utf-8") as log:
        for flag, label, marker in stages:
            progress.update(label)
            log.write(f"\n=== {flag} ===\n"); log.flush()
            found = False
            try:
                with subprocess.Popen(["bash", str(READER / "reproduce.sh"), flag], env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, errors="replace", bufsize=1) as proc:
                    for line in proc.stdout:
                        log.write(line); log.flush()
                        if verbose:
                            print(line, end="", flush=True)
                        elif flag == "--prepare":
                            for needle, status in labels:
                                if needle in line:
                                    progress.update(status)
                        found |= marker in line
                    code = proc.wait()
            finally:
                progress.clear()
            if code != 0 or not found:
                print(f"BLOCKED: {flag}; exit={code}; expected marker observed={found}", file=sys.stderr)
                print(f"Technical log: {log_path}\nPreserved work root: {work}", file=sys.stderr)
                return code if code > 0 else 1
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replay", type=Path, metavar="WORK_ROOT", help="display an existing enhanced G1 evidence directory; no live execution")
    ap.add_argument("--work-root", type=Path, help="new work root for a live run")
    ap.add_argument("--verbose", action="store_true", help="show complete underlying logs as well as retaining them")
    ap.add_argument("--plain", action="store_true", help="no ANSI styling or transient terminal output")
    ap.add_argument("--render-live", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--log", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.replay and args.render_live:
        ap.error("choose one render mode")
    if args.replay and args.work_root:
        ap.error("--replay and --work-root are mutually exclusive")
    try:
        if args.replay or args.render_live:
            work = (args.replay or args.render_live).resolve()
            if args.render_live:
                require(args.log is not None and PASS in args.log.read_text(encoding="utf-8"),
                        "completed live execution log required")
            render(work, replay=bool(args.replay), plain=args.plain, log=args.log)
            return 0
        if args.work_root:
            work = args.work_root.expanduser().resolve()
            require(not work.exists(), "work root must be new")
            require(work.parent.is_dir(), "work root parent must already exist")
            log = work.parent / (work.name + ".execution.log")
        else:
            base = Path.home() / "orbitfabric-g1-runs"
            base.mkdir(exist_ok=True)
            parent = Path(tempfile.mkdtemp(prefix="run-", dir=base))
            work, log = parent / "runtime", parent / "execution.log"
        print("OrbitFabric / SAFE Is Not Ready", flush=True)
        code = execute(work, log, args.verbose, args.plain)
        if code:
            return code
        # Rich is already available in the prepared native environment; no UI-specific install.
        cmd = [str(work / "native/.venv/bin/python"), str(Path(__file__).resolve()),
               "--render-live", str(work), "--log", str(log)]
        if args.plain:
            cmd.append("--plain")
        return subprocess.call(cmd)
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as exc:
        print(f"DISPLAY/EXECUTION BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
