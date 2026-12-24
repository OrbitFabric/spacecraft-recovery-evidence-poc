# G1: SAFE Is Not Ready

> **The proof-of-concept phase concluded on 24 December 2026.** This directory preserves the executable experiment and evidence behind [Engineering Story R4 · SAFE Is Not Ready](https://github.com/OrbitFabric/orbitfabric-reference-mission/blob/main/docs/engineering-stories/r4-safe-is-not-ready/index.md).

For a new run, start with the [R4 Reference Project](https://github.com/OrbitFabric/orbitfabric-reference-mission/blob/main/engineering-stories/04-safe-is-not-ready/reference-project/README.md). It identifies the exact revision to check out in this repository. The [Technical Deep Dive](https://github.com/OrbitFabric/orbitfabric-reference-mission/blob/main/docs/engineering-stories/r4-safe-is-not-ready/technical-deep-dive.md) explains how the observations support each assessment.

## Review record

The bounded G1 experiment and C+ re-observation were consolidated through [merged PR #6](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/pull/6). Gonçalo Dessin das Graças completed source-level and article review, confirming readiness for publication. The 9 December OpenSVF v1.4.0 live run and replay passed locally; independent reproduction of the complete C+ campaign is not claimed. A bounded assessment is not spacecraft recovery authorization.

**Historical status (2026-12-03):** the original C+ local run `g1-cplus-ad7a0ff089f4` was recorded on OpenSVF v1.3.0; its original review evidence and status remain preserved in their pinned revision.

**Review update (2026-12-09):** [C+ rerun `g1-cplus-db3c1d041d16`](evidence/g1-cplus-db3c1d041d16/README.md) passed locally on openSVF v1.4.0 with openOBSW v0.20 and the identical Release binary. The four recorded `tc_syncs_missed` counters are zero. The December 3 evidence remains unchanged and is reproducible from its [original reader revision](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/tree/b091f25a233ce2ecb750a8dd7b7f8820bf755e56/experiments/g1).

## Run the experiment from the pinned checkout

From the repository root, on Linux or WSL with Python 3.12, Git, CMake, Ninja, a C compiler, curl, unzip and access to GitHub and Python package sources:

```bash
./experiments/g1/run.sh
```

Use `--verbose` for full execution logs, `--plain` for non-interactive output, or `--work-root /absolute/new/g1-runtime` to choose a new workspace whose parent exists. The console performs offline checks, isolated preparation and one live experiment. The public CLI passed end to end from a fresh checkout on December 9, followed by read-only replay. The December 3 run used the underlying reader workflow.

For exact dependency pins, build identity, stage-by-stage execution and output details see the [reader guide](reader/README.md). For console behavior and replay requirements see the [console guide](reader/ux/README.md).

## Inspect the recorded experiment

The [December 9 review evidence](evidence/g1-cplus-db3c1d041d16/README.md) contains the original retained capture, projections, assessments, binding, Integration Result and build record, plus explicitly derived receipt excerpts and path-redacted CLI transcripts. Verify its subset with `sha256sum -c SHA256SUMS` from that directory.

The [December 3 review evidence](evidence/g1-cplus-ad7a0ff089f4/README.md) includes the original parsed telemetry capture, assessment views, assessments, adapter binding and Integration Result, decoded observations, build record and checksum manifests. It also contains explicitly derived receipt excerpts. Verify the shared subset:

```bash
(cd experiments/g1/evidence/g1-cplus-ad7a0ff089f4 && sha256sum -c SHA256SUMS)
```

This subset is for inspection, not executable replay. For a complete retained work root with original receipts:

```bash
./experiments/g1/run.sh --replay /absolute/path/to/work-root
```

Replay checks the retained evidence and displays saved assessments without running the simulator. It cannot authenticate producer custody or replace independent reproduction.

## Experimental contrast

| Case | Observation | Bounded thermal assessment |
| --- | --- | --- |
| A | Historical capture: five HK1 at 650 raw, five HK3 SAFE | `ADMISSIBLE` |
| B | Historical capture: five HK1 at 1300 raw, five HK3 SAFE | `NOT_ADMISSIBLE` |
| C | Exactly A minus three retained HK1 reports | `INDETERMINATE` |
| C+ first window | 5-10 s; all five HK1 captured, three left out after capture; retained HK1 2/5, HK3 SAFE 5/5 | `INDETERMINATE` |
| C+ additional request | 10-11 s; read-only TC(20,3), correlated native responses | Additional observation |
| C+ fresh window | 11-16 s; HK1 5/5 at 650 raw, HK3 SAFE 5/5 | `ADMISSIBLE` |

C is an offline projection of A, not a separate execution or physical telemetry loss. C+ is a separate continuous host-SIL run with one simulator process. The first assessment remains unchanged. The later window contains fresh housekeeping reports; the intervening parameter response reads the same held onboard parameter slot as HK1; it adds command-path and liveness evidence, not an independent temperature measurement.

## Responsibilities and scope

- OrbitFabric Core 1.3.0 owns the validated mission entities and declared threshold.
- Released OrbitFabric openOBSW/openSVF adapter v0.1.2 resolves four existing native targets without allocating IDs.
- openOBSW v0.20 executes native monitoring, events and mode behavior; openSVF supplies stimulus and parsed telemetry acquisition (v1.3.0 in the December 3 evidence; v1.4.0 in the December 9 run).
- The frozen PoC evaluator v0.4 owns the five-second, five-sample thermal policy. The PoC reader and runner own admission, additional-observation orchestration and supplemental checks.

The model declares a fault above 1250 raw; the assessment requires values strictly below 1250 for clearance. RC-03 remains partial, RC-04 is not demonstrated and RC-05 is bounded to the available capture and provenance checks. No SAFE exit, full spacecraft readiness, authenticated raw-wire custody or flight-hardware qualification is claimed.

## Repository layout

| Path | Purpose |
| --- | --- |
| `mission/` | Nine-file synthetic OrbitFabric Mission Model |
| `reader/` | Current adapter-bound acquisition, preparation, native execution, evidence verification and console |
| `fixtures/` | Immutable historical A/B/C captures, frozen verdicts and checksums |
| `g1_offline_evaluator_v0_4.py` | Frozen independent assessment policy |
| `g1_core_native_trace.py`, `g1_cplus.py`, `test_g1_cplus.py` | Historical PoC-local validation and runner, plus regression tests; not an alternative supported integration path |
| `evidence/` | Consolidated review subset and provenance |

The earlier November 26 experiment used a PoC-local binding and a passive request, with windows 5-10 s and 10-15 s. Its [engineering handoff](../../docs/experiments/g1-engineering-handoff-20261126.md) and [historical transcript](../../docs/experiments/g1-local-replay-observation-log-20261126.md) remain available for provenance. They must not be interpreted as the December 3 adapter-bound execution. For the original PoC-local reproduction commands, consult the [historical G1 guide at its preserved source revision](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/blob/8766d25f6453a420bc059b32620cd927a949059b/experiments/g1/README.md).

The [G1 implementation and review PR #6](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/pull/6) has been merged. The [initial design proposals](../../docs/proposals/README.md) remain historical discussion material, not accepted recovery specifications. Issues #2–#4 preserve broader evidence-interface and recovery-policy questions outside the completed experiment.
