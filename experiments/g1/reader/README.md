# G1 consolidated adapter-bound PoC candidate

Status: local WSL preparation and enhanced C+ host-SIL execution PASS, 2026-12-03 (`g1-cplus-ad7a0ff089f4`). Independent review, publication and joint G1 approval remain pending. This is not a new adapter release or product qualification.

## Operational path

From the repository root, use `./experiments/g1/run.sh` for the user-facing console; `--verbose` shows detailed logs. The recorded local run used the underlying `reproduce.sh` path; console replay and presentation tests were verified separately. A fresh-checkout end-to-end live execution of the public console entry point remains pending. For the lower-level engineering path, use `reproduce.sh` here. The original G1 runner, fixtures and frozen evaluator in the parent directory remain historical evidence and regression inputs. Do not use the historical PoC-local binding as a second operational integration. The released adapter v0.1.2 wheel is acquired from the exact published Catalog entry, never rebuilt.

- Core 1.4.0 at `8037759580f251714b3d0ddd9b5ed7058e161d3c` and GitHub Release Source at `d3756262f9bc2f22bde789a8c06db8944b6dc120` resolve the exact Catalog entry at commit `40fd0ada2019d5eb4a23985b2264708ec676ae91`.
- The acquired descriptor and wheel are independently compared to the known public release SHA-256 values. Metadata may use a GitHub token; public assets are fetched anonymously. The acquisition receipt is retained.
- The separate Core 1.2.0 host installs the exact acquired release once and executes the supported G1 guarded runner from adapter commit `d6d9cdac7c8e9f37fee8336668b4c49b50e45151`. Oracle v2 supplies the exact reviewed Core Integration Input Set and binding profile. The native roots used to resolve the binding are the same roots used by the live runner.
- The native environment retains the prior reader Core 1.3.0, openOBSW v0.20 and openSVF v1.3.0 pins. The simulator is built with CMake Release and Ninja; the independently reproduced historical GCC 13.3.0 Release binary SHA-256 is `4672bdc9473d6097b6a7dfba4085992b4013b6e99b84f4f1e97c628ef662ba7b`. The new build identity is recorded rather than assumed. The actual dependency inventory and toolchain are recorded, not claimed to be a universal lockfile.

Linux/WSL, Python 3.12, git, CMake, Ninja, C compiler, curl, unzip and access to public GitHub/Python package sources are required. No credentials are committed. Work in a new directory outside the experiment checkout.

```bash
export G1_WORK_ROOT=/absolute/new/g1-runtime
bash experiments/g1/reader/reproduce.sh --offline
bash experiments/g1/reader/reproduce.sh --prepare
bash experiments/g1/reader/reproduce.sh --live
```

`--all` combines the three commands. Preparation includes one actual product acquisition and one G1 binding resolution, not the Catalog E2E suite or the product's G1/Power regression campaign. A failed preparation is retained for diagnosis. Do not delete historical evidence or overwrite a run directory. `--live` refuses an existing final-run directory. A successful local run still needs review of the actual evidence before publication.

## Experiment and boundaries

The frozen evaluator v0.4 retains its five-second policy. A/B/C are reused offline, never rerun as native campaigns. A new C+ run uses a single host simulator and two passive windows. The first retains two of five HK1 observations by controlled projection. The new S3 checker reports interior missing sequence counts in the pinned TM(3,25) context; it cannot identify their cause, detect omissions outside the observed span, or prove raw-wire completeness. The full source and the second fresh window must have contiguous observed S3 spans. Counter wrap is handled; duplicate or ambiguous jumps are not classified as known missing counts.

A single native TC(20,3) read-only query is sent in an isolated one-second interval after the first assessment. Its parameter identity is obtained from the adapter-produced binding. S1 replies are matched against the complete TC identity; the native TM(20,2) parameter report is associated with that single request interval and exact parameter ID. The report gives the value held on board, not a new independent sensor measurement. The request interval is retained in the full capture and omitted from both passive assessment views. The second window starts after the request interval and contains only fresh HK. The first assessment remains unchanged.

The runtime separately checks all parsed S5 events from fault clearance through the second window, including the isolated request interval. Thermal recurrence and observed STANDBY/NOMINAL exit events are contradictory. ParameterStore temperature and validity writes are captured separately from TM and checked per post-clear tick. These are simulator-side writes, not independently captured sensor-wire frames. The timestep is explicitly 0.1 s. Public LinkHealth exit and mode records are used; process identity and fixture store access remain intentional pinned host-fixture dependencies. The openSVF 1.3.0 missed-TC-sync counter limitation remains; exact S1 correlation and isolated passive windows constrain the claim, not remove that limitation.

The supplemental controls are PoC-side admission checks, not a rewritten evaluator. `ADMISSIBLE` is only a bounded thermal result. No SAFE exit, full spacecraft readiness, historical repair, authenticated producer custody, flight hardware qualification or proof of raw-wire completeness is claimed. HK2 is supplementary historical evidence; it is not promoted to a new mandatory verdict criterion.

## Output

`G1_WORK_ROOT` preserves the Catalog acquisition receipt, official wheel and descriptor, install record, native build record, guard receipt and exact binding/result. The new `final-run/` contains the full parsed capture, two projections, frozen assessments and supplemental checks, the run report and checksum manifest. The downstream reader separately rechecks source-view membership, the adapter-bound decoded observations, S3, S1/S20 correlation, continuous S5 and post-clear stimulus writes.

Historical C+ captures from 2026-11-30 remain sealed in the previously retained evidence archive. They are not relabeled as a run of v0.1.2. The [review evidence subset](../evidence/g1-cplus-ad7a0ff089f4/README.md) retains the original path-free artifacts and separately identifies the receipt excerpts. It is not a runnable replay directory. Nothing in this candidate declares joint acceptance or publishes a new release.
