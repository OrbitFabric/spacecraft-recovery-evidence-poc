# G1 C+ review delta: openSVF v1.4.0

Status: local clean-checkout CLI execution, replay and evidence admission PASS on 2026-12-09; joint acceptance pending.
Run: `g1-cplus-db3c1d041d16`.
Executed source commit: `c6d2522aa2719059832de76224caabb9a9fbfd47`; tree `5bcca4f1e0416dbe194bcbc91c33fd012e7c94de`.

This separate run responds to [the upstream review](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/pull/6#issuecomment-7533055620). It does not replace or relabel the [December 3 evidence](../g1-cplus-ad7a0ff089f4/README.md).

| Item | Recorded result |
| --- | --- |
| Native revisions | openOBSW v0.20 `a4c5671`; openSVF v1.4.0 `2379d07` |
| Simulator | GCC 13.3.0, CMake Release, identical SHA-256 `4672bdc9473d6097b6a7dfba4085992b4013b6e99b84f4f1e97c628ef662ba7b` |
| Adapter | Official v0.1.2; four semantically unchanged bindings; PoC-specific guarded delta, not a new supported product qualification |
| First passive window | 5-10 s; all five HK1 captured; indices 54, 60, 66 excluded from the retained view; retained HK1 2/5, HK3 SAFE 5/5; INDETERMINATE |
| Isolated observation | 10-11 s; read-only TC(20,3), parameter 1, sequence 3; correlated native TM at source indices 70, 71, 72 |
| Second passive window | 11-16 s; HK1 5/5 at 650 raw, HK3 SAFE 5/5; ADMISSIBLE for the later thermal window only |
| LinkHealth | `tc_syncs_missed = 0` at both assessments and before/after request; 110 parsed TM, zero drops, four TCs accepted and completed |
| Coverage | S3 gaps 45, 51, 57 in the retained view only; full post-clear observed S3 span 30-97 contiguous; no parsed post-clear S5 events |
| Stimulus | 160 ticks at 0.1 s, 640 ParameterStore writes, 110 post-clear ticks |

TM(20,2) reads the same held onboard parameter slot as HK1 and adds command-path and liveness evidence, not independent thermal measurement. The first verdict is unchanged. No SAFE exit, spacecraft-wide readiness, authenticated wire-level custody or flight-hardware qualification is implied. The new counter is producer-reported LinkHealth. The S3 continuity check remains limited to openOBSW v0.20; see the [reader guide](../../reader/README.md) for the v0.21 migration boundary.

The official adapter wheel, original oracle v2 and frozen evaluator v0.4 are unchanged. The new profile changes only the openSVF commit and profile version, with corresponding provenance. The PoC-local comparator uses the unchanged released host guard and the original sealed oracle. The semantic oracle receipt's historical offline replay is not the native C+ execution; the latter has its own capture and assessment records.

## Evidence layout

- `final-run/`, `attempts/g1/`, `r0-build-record.json`: original retained bytes, including inner checksum manifests.
- `receipt-excerpts.json`: explicitly derived receipt projections, preserving original SHA-256 links; local paths and instance IDs removed.
- `cli-live.txt`, `cli-replay.txt`, `python-dependencies.redacted.txt`: derived transcripts and dependency inventory with the workstation prefix replaced. `presentation-provenance.json` records original and derivative digests.
- `SHA256SUMS`: shared-subset integrity, not a signature.

The original private review archive SHA-256 is `310c4f3790fa2d8269d2355403b36248f826750f30aa873db0b6c951f1c00fad`. No dependent capture or assessment digest has been rewritten. This public subset is for inspection and is not an executable replay workspace; original receipts are required for replay. Verify with `sha256sum -c SHA256SUMS` from this directory. To reproduce a new experiment use the pinned public CLI from the repository root (`./experiments/g1/run.sh`). Independent reproduction and joint acceptance remain pending.
