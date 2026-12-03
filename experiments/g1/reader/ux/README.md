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
The shared repository review subset contains derived receipt excerpts, not the
original receipts, and is not a replay input. The public-facing live entry point has not yet been exercised end to end from a fresh checkout. The underlying runner passed locally on December 3, 2026; replay and presentation tests passed separately.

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
