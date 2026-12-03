# G1 consolidated host-SIL review evidence

Status: local execution PASS, independent review and joint acceptance pending.
Recorded run: `g1-cplus-ad7a0ff089f4` (2026-12-03).
Consolidated experiment and CLI source: `57533c085998bd82e32d133e467c302780511743`.
The 17 reader files in that revision were compared byte-for-byte with the sealed local execution source before commit. CLI replay and its seven presentation tests were verified separately after the host-SIL run. The new public-facing live entry point has not yet been exercised end-to-end from a fresh checkout.

## Review focus

| Review topic | Recorded result |
| --- | --- |
| Released adapter | v0.1.2, exact Catalog acquisition and guarded existing-target binding |
| Simulator stimulus | 160 ticks at 0.1 s; 640 ParameterStore writes across temperature and validity ports; 110 post-clear ticks |
| First passive window | 5-10 s; HK1 2/5, HK3 SAFE 5/5; S3 interior omissions 45, 51, 57; INDETERMINATE |
| Additional observation | 10-11 s; read-only TC(20,3), parameter 1, sequence 3; TM(1,1), TM(20,2), TM(1,7) at source indices 70, 71, 72 |
| Fresh passive window | 11-16 s; HK1 5/5, HK3 SAFE 5/5; S3 counts 67-97 contiguous; ADMISSIBLE for the later thermal window only |
| Full post-clear source | S3 counts 30-97 contiguous; no parsed S5 events observed after clearance |
| Link counters | 110 parsed TM, zero reported TM drops; four TCs accepted and completed |

The first assessment is not repaired retroactively. The three omissions are deliberate in the retained view, not physical telemetry loss. The S20 reply is a held onboard parameter, not a fresh independent sensor measurement. S1 replies match the request identity; S20 is associated by parameter ID within the isolated single-request interval. There is no recovery command or SAFE-exit authority. Other subsystems are outside the assessment. The pinned openSVF 1.3.0 TC-sync counter limitation remains; no raw-wire completeness claim is made. The original frozen evaluator is unchanged.

## Evidence layout

- `final-run/`: original full parsed capture, views, assessments, reports and adapter-decoded observations, byte-identical to the sealed local run.
- `attempts/g1/`: original integration result and existing-target binding.
- `r0-build-record.json`: original build record.
- `receipt-excerpts.json`: explicitly derived projection of the original acquisition, installation and guard receipts. Workstation-specific path fields are omitted or made runtime-relative. Original receipt digests are recorded; no dependent capture digests are rewritten.
- `SHA256SUMS`: checksum manifest for the shared subset, not a signature or authenticated custody proof.

The original local evidence archive remains sealed separately. These excerpts are not a substitute for the original guard receipt and cannot satisfy the CLI replay's exact receipt-digest check. This subset is for direct inspection, not a runnable replay directory. A public replay distribution, if included, must preserve or explicitly account for that distinction.

From this directory, verify `sha256sum -c SHA256SUMS`, then inspect the assessment and capture. The retained original inner manifests can also be verified in `final-run/` and `final-run/adapter-observation/`.

For a new experiment use `./experiments/g1/run.sh` from the PoC repository root, with the prerequisites in `experiments/g1/reader/README.md`. `--verbose` exposes detailed execution logs. Independent reproduction is invited, not claimed by this package.
