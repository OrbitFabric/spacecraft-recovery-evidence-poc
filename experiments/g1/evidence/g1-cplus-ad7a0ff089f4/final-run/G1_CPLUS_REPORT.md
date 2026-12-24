# G1 C+ - one process, two observation windows

**Status:** local host-SIL candidate; independent review pending.
Run: `g1-cplus-ad7a0ff089f4`; Simulator PID during run: `199191` (one process).
Core Input Set SHA-256: `578f6f8a0d390ac77d4d318ebc8343dab2487d565dde15af1ed395fcc7a5439b`.
openSVF `9bf3f3a29696f695a6406080ad4436cb4a5154fc`; openOBSW `a4c56715cbf57e34d7812b71a4d5f32cf9285b18`.

| | First retained window | Second fresh window |
|---|---|---|
| Simulated interval (s) | 5.0-10.0 | 11.0-16.0 |
| HK1 | 2 of 5 | 5 of 5 |
| HK3 SAFE | 5 of 5 | 5 of 5 |
| Frozen v0.4 verdict | `INDETERMINATE` | `ADMISSIBLE` |

First assessment was completed before fresh acquisition; the observation request
was produced from its admitted UNKNOWN coverage criteria. Original omitted
HK1 packet indices: `[54, 60, 66]`; these were not reconstructed.
A read-only TC(20,3) was sent between the two passive windows; exact S1 replies and TM(20,2) were correlated.
The second view retains initial fault-entry TM but uses **only new** post-fault
HK from the second window. The full source capture retains both intervals.

The second verdict applies only to the **later interval**. It does not
revise the first verdict or prove unobserved recurrence absence.
RC-03 remains partial and RC-04 not demonstrated. No SAFE exit command.

Evidence manifests are unsigned SHA-256 checksums, **not** authenticated custody.
