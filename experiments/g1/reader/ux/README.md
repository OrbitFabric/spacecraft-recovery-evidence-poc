# Reference Project console

This presentation layer does not change `reader/reproduce.sh`, the native runner,
reader, guarded execution, or frozen evaluator. The experiment is owned by those
components. The console displays their retained output only after completion;
progress during execution is a stage indicator, not simulated live telemetry.

From `experiments/g1` (see the [reader guide](../README.md) for prerequisites):

```bash
./run.sh                              # new host-SIL workspace under ~/orbitfabric-g1-runs
./run.sh --verbose                    # complete technical output, also retained in a log
./run.sh --replay /path/to/work-root   # read existing enhanced C+ evidence, no SIL
./run.sh --replay /path/to/work-root --plain
```

The `--replay` directory must contain `final-run/`, `guard-receipt.json`,
`acquisition.json` and the two binding files under `attempts/g1/`. An extracted archive with all original files and that layout also works.
The shared repository review subsets contain derived receipt excerpts, not the
original receipts, and are not replay inputs. The public live entry point passed end to end from a fresh checkout on December 9, 2026, with openSVF v1.4.0 and openOBSW v0.20. Replay passed separately on the same recorded evidence. See the [December 9 run](../../evidence/g1-cplus-db3c1d041d16/README.md).

The local checksums and binding links
are checked before displaying the saved assessments. This is not an independent
requalification, an authenticated evidence seal or a new live run.

An interactive terminal clears the current progress line between stages; redirected
output or `--plain` uses brief permanent lines. Rich is reused from the prepared
native Python environment when available; the standard-library fallback does not
require installing UI dependencies. All underlying process output is saved in
`execution.log` (or `<work-root>.execution.log` for an explicit new work root).
Failures stop subsequent stages and preserve the log and partial workspace.

Presentation regression tests use explicitly synthetic fixtures, not flight evidence:

```bash
python3.12 -m unittest discover -s reader/ux -p test_console.py -v
```
