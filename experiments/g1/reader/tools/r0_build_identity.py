#!/usr/bin/env python3
"""G1 R0 local-build identity. SHA-256 is equality metadata, not trusted custody."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


class BuildIdentityError(ValueError):
    pass


def require(pred: bool, message: str) -> None:
    if not pred:
        raise BuildIdentityError(message)


def digest(path: Path) -> str:
    require(path.is_file(), f"missing file: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_rev(path: Path) -> str:
    return subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True
    ).strip()


def tool_version(*command: str) -> str:
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    return (result.stdout or result.stderr).strip().splitlines()[0]


def make_build_record(work: Path, expected_svf: str, expected_obsw: str) -> dict:
    work = work.resolve()
    sim = work / "upstream/opensvf/bin/obsw_sim"
    cache = work / "build/openobsw/CMakeCache.txt"
    svf = work / "upstream/opensvf"
    obsw = work / "upstream/openobsw"
    freeze = work / "python-dependencies.lock.txt"
    require(freeze.is_file(), "missing installed-environment package snapshot")
    require(git_rev(svf) == expected_svf, "openSVF source SHA mismatch")
    require(git_rev(obsw) == expected_obsw, "openOBSW source SHA mismatch")
    require(sim.is_file(), "simulator was not built")
    require(cache.is_file(), "missing CMakeCache.txt: build recipe not established")
    return {
        "kind": "g1.reader_local_build_record",
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_revisions": {"opensvf": expected_svf, "openobsw": expected_obsw},
        "simulator": {"path_from_work": "upstream/opensvf/bin/obsw_sim", "sha256": digest(sim), "size_bytes": sim.stat().st_size},
        "cmake_cache": {"path_from_work": "build/openobsw/CMakeCache.txt", "sha256": digest(cache)},
        "python_dependencies": {"path_from_work": "python-dependencies.lock.txt", "sha256": digest(freeze)},
        "build_contract": {
            "cmake_generator": "Ninja", "build_type": "Release",
            "OBSW_BUILD_TESTS": "OFF", "OBSW_BUILD_SIM": "ON",
            "source_subdir": "upstream/openobsw", "binary_target": "obsw_sim",
            "uses_isolated_python": True,
        },
        "toolchain": {
            "python": sys.version.split("\n")[0],
            "platform": platform.platform(),
            "cmake": tool_version("cmake", "--version"),
            "ninja": tool_version("ninja", "--version"),
            "cc": tool_version("cc", "--version"),
        },
        "scope": "local-build equality check; no authenticity, independent producer custody or flight qualification",
    }


def verify_build_record(work: Path, record_path: Path, *, expected_svf: str, expected_obsw: str) -> dict:
    work = work.resolve()
    require(record_path.is_file(), "missing reader build record")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    require(isinstance(record, dict), "build record must be a JSON object")
    require(record.get("kind") == "g1.reader_local_build_record" and
            record.get("schema_version") == 1, "unsupported build record")
    expected_pins = {"opensvf": expected_svf, "openobsw": expected_obsw}
    require(record.get("source_revisions") == expected_pins, "build source pins differ")
    sim = record.get("simulator")
    require(isinstance(sim, dict), "missing simulator identity")
    require(sim.get("path_from_work") == "upstream/opensvf/bin/obsw_sim", "unexpected simulator path")
    recorded_hash = sim.get("sha256")
    require(isinstance(recorded_hash, str) and re.fullmatch(r"[0-9a-f]{64}", recorded_hash) is not None,
            "invalid simulator digest")
    current_binary = work / sim["path_from_work"]
    require(digest(current_binary) == recorded_hash, "simulator changed after local build record")
    require(sim.get("size_bytes") == current_binary.stat().st_size, "simulator size mismatch")
    cache = record.get("cmake_cache")
    require(isinstance(cache, dict) and cache.get("path_from_work") == "build/openobsw/CMakeCache.txt",
            "unexpected CMake build cache identity")
    require(digest(work / cache["path_from_work"]) == cache.get("sha256"),
            "CMakeCache modified after recorded build")
    deps = record.get("python_dependencies")
    require(isinstance(deps, dict) and deps.get("path_from_work") == "python-dependencies.lock.txt",
            "missing environment snapshot identity")
    require(digest(work / deps["path_from_work"]) == deps.get("sha256"),
            "Python environment snapshot modified after recorded build")
    require(git_rev(work / "upstream/opensvf") == expected_svf, "openSVF HEAD changed")
    require(git_rev(work / "upstream/openobsw") == expected_obsw, "openOBSW HEAD changed")
    return record


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--svf-pin", required=True)
    p.add_argument("--obsw-pin", required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", type=Path)
    mode.add_argument("--verify", type=Path)
    a = p.parse_args()
    try:
        if a.write:
            record = make_build_record(a.work, a.svf_pin, a.obsw_pin)
            a.write.parent.mkdir(parents=True, exist_ok=True)
            require(not a.write.exists(), "build record exists; do not silently overwrite provenance")
            a.write.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")
            print("R0 BUILD IDENTITY: WRITTEN", a.write)
            print("  simulator SHA256:", record["simulator"]["sha256"])
        else:
            record = verify_build_record(a.work, a.verify, expected_svf=a.svf_pin, expected_obsw=a.obsw_pin)
            print("R0 BUILD IDENTITY: PASS")
            print("  simulator SHA256:", record["simulator"]["sha256"])
    except (BuildIdentityError, OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"R0 BUILD IDENTITY: BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
