# SAFE Is Not Ready

### What evidence do we actually need before allowing spacecraft mission operations to resume?

> **The proof-of-concept phase concluded on 24 December 2026.** The findings are published in OrbitFabric Reference Mission as Engineering Story R4.

- [Read the Engineering Story · SAFE Is Not Ready](https://github.com/OrbitFabric/orbitfabric-reference-mission/blob/main/docs/engineering-stories/r4-safe-is-not-ready/index.md) to see why identical spacecraft behavior can lead to different assessments.
- [Reproduce the experiment · R4 Reference Project](https://github.com/OrbitFabric/orbitfabric-reference-mission/blob/main/engineering-stories/04-safe-is-not-ready/reference-project/README.md) for the pinned source revision, setup and run instructions.
- [Explore the Technical Deep Dive](https://github.com/OrbitFabric/orbitfabric-reference-mission/blob/main/docs/engineering-stories/r4-safe-is-not-ready/technical-deep-dive.md) for the telemetry, assessment rules and evidence limits.

This repository preserves the executable G1 experiment, recorded observations and review history behind R4. The Reference Project points back here for the exact source and evidence used in the story.

## Experiment and review record

[OrbitFabric](https://github.com/OrbitFabric), [OpenOBSW](https://github.com/lipofefeyt/openobsw) and [OpenSVF](https://github.com/lipofefeyt/opensvf) collaborated on the host-SIL experiment and C+ re-observation consolidated in [PR #6](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/pull/6). Gonçalo Dessin das Graças, maintainer of OpenOBSW and OpenSVF, reviewed the source and article and confirmed readiness for publication. [PR #7](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/pull/7) records that review.

The 9 December native run and CLI replay passed locally. Independent reproduction of that complete campaign remains unverified. A thermal `ADMISSIBLE` verdict alone never authorizes the resumption of spacecraft operations.

> **Historical status (2026-12-03):** The first C+ execution used the released adapter v0.1.2, OpenOBSW v0.20 and OpenSVF v1.3.0. Original evidence and its earlier review status remain preserved in the versioned record.

**Review update (2026-12-09):** the [new C+ run](experiments/g1/evidence/g1-cplus-db3c1d041d16/README.md) passed locally through the public CLI from a clean checkout, using openSVF v1.4.0, unchanged openOBSW v0.20 and the released adapter v0.1.2. All four recorded TC-sync counters are zero. The December 3 result and original evidence remain unchanged.

## The question

A spacecraft enters SAFE after an anomaly. Later, the triggering condition appears to have cleared.

**Is that sufficient to justify resuming operations?**

The experiment distinguished four questions.

1. **Behavior:** What actually happened in the onboard software?
2. **Observation:** What did the verification system capture?
3. **Integrity:** Is that evidence complete, correctly interpreted, and temporally trustworthy?
4. **Assessment:** What conclusion, if any, is justified against explicit mission-level recovery criteria?

A passing test is not automatically sufficient evidence, and entry into SAFE is not itself a return-to-operations authorization.

## Experimental contrast

The original A/B/C design uses one thermal anomaly with controlled variations of *behavior* and *evidence availability*:

| Case | Underlying behavior | Available evidence | Target assessment |
| --- | --- | --- | --- |
| **A · Thermal clearance supported** | Simulated fault cleared; thermal observations remain below the limit | Sufficient and valid | **ADMISSIBLE** |
| **B · Thermal clearance contradicted** | Fault persists or recurs | Sufficient and valid | **NOT ADMISSIBLE** |
| **C · Evidence gap** | Same underlying execution as A | Critical observation or continuity is missing | **INDETERMINATE** |

These are **story-local bounded recovery-assessment categories**, not native OpenSVF campaign verdicts. The retained local runs and final maintainer review support publication of this bounded experiment; they do not establish independently repeated C+ execution or a general recovery policy.

**A versus C is the decisive comparison:** identical underlying recovery behavior can justify different conclusions when the quality of available evidence changes.

Malformed or unverifiable evidence must be **rejected at the input-validation boundary**. It is not a fourth operational verdict.

## Complementary responsibilities

| System | Role in the investigation |
| --- | --- |
| **openOBSW** | Actual onboard-software behavior in a controlled host-simulator execution: monitoring, events, mode management, and fault response |
| **openSVF** | Simulation equipment, fault application and clearance, native host-SIL execution infrastructure and parsed telemetry acquisition |
| **PoC-local evaluator and reader** | Evidence admission, bounded thermal assessment, further-observation request, orchestration and supplemental checks |
| **OrbitFabric Core and adapter** | Core-owned mission semantics and explicit read-only bindings to existing native SRDB definitions; no recovery-policy ownership |

The consolidated experiment implements this separation through explicit integration and observation interfaces. A general, reusable Evidence Bundle and broader recovery-assessment contract remain open for further design and review in issues #2-#4. This PoC does not assume that all proposed recovery semantics or evidence exporters already exist in OrbitFabric or OpenSVF.

## G0: historical source-feasibility baseline

The [original concept and experimental-design drafts](docs/proposals/README.md) recorded a genuine source-audit blocker: openOBSW had no simulator-driven S12-monitorable temperature that could clear while SAFE, and several observation/time semantics were not yet aligned.

Since that review, upstream changes have materially advanced the executable baseline:

- **openOBSW v0.19** ([release](https://github.com/lipofefeyt/openobsw/releases/tag/v0.19), commit `c9fdc5d`) adds the **v4 thermal sensor frame**, simulator mode-entry events, TM OBT timestamps, temperature/S12 event encoding corrections, and STM32H7 S12-to-SAFE coupling. The STM32H7 coupling has Renode evidence, **not hardware qualification**.
- **openSVF** ([PR #198](https://github.com/lipofefeyt/opensvf/pull/198), commit `034945e`) pins v0.19, provides the F1 OBC thermal input model with fault injection and explicit clearance, decodes HK set 1 by SRDB, and includes source-backed upstream **A-like and B-like L3 integration tests**. Upstream openSVF CI passed at that commit.
- **Scope changed:** across the v0.19 PR train, **#124-#126 and #128-#130 touched `src/`; only #127 did not**. The thermal input is **consumed only in the host simulator**, while FreeRTOS S12/SAFE coupling was demonstrated under Renode with a different parameter and not on hardware. See the [per-PR scope reconciliation](docs/gates/g0-source-baseline-20261120.md#4-scope-change-disclosure).
- **Residual caveat:** openOBSW's v0.19 release CI had 10 passed jobs and one ZynqMP bare-metal job failure at **toolchain installation**. This is not an all-green qualification, but it does not block host-SIL G1 design.
- **Critical boundary:** the executed upstream tests are **not** OrbitFabric recovery verdicts, continuous TM evidence custody, or a PoC outcome C. Keeping SAFE after the fault clears is behavior under observation, not an autonomous return to operations.

See [G0 source and CI reconciliation](docs/gates/g0-source-baseline-20261120.md) for pinned sources, PRs, scope changes and the disposition later closed via PR #5 and issue #1. The [Evidence Field Inventory v0.1 proposal](docs/design/evidence-field-inventory.md) identifies what can actually be captured, what requires qualification and what is still unavailable.

## G1: consolidated adapter-bound reference experiment

The [G1 experiment guide](experiments/g1/README.md) describes the implementation preserved here. The [reader guide](experiments/g1/reader/README.md) documents the exact released adapter, dependencies, preparation and execution. From the repository root:

```bash
./experiments/g1/run.sh
```

The public-facing live entry point passed end to end from a fresh checkout on December 9, 2026, followed by read-only replay. Use the R4 Reference Project above to reproduce the pinned run.

| Experiment | Observation boundary | Bounded thermal assessment |
| --- | --- | --- |
| A | Historical capture: five HK1 at 650 raw, five HK3 SAFE | `ADMISSIBLE` |
| B | Historical capture: five HK1 at 1300 raw, five HK3 SAFE | `NOT_ADMISSIBLE` |
| C | Exactly A minus three retained HK1 reports | `INDETERMINATE` |
| C+ | Separate one-process run: 5-10 s incomplete retained view, 10-11 s read-only TC(20,3), 11-16 s fresh passive window | `INDETERMINATE` then later-window `ADMISSIBLE` |

C is an offline projection, not an independent run or physical telemetry loss. The C+ request reads the same held onboard parameter slot as HK1 and does not change mode. It adds command-path and liveness evidence, not an independent temperature measurement. The frozen v0.4 evaluator owns the five-second policy; the released adapter resolves native bindings without allocating IDs. A later assessment cannot repair earlier missing evidence. RC-03 remains partial, RC-04 is not demonstrated and RC-05 is bounded to the available capture and provenance checks.

The [December 3 review evidence](experiments/g1/evidence/g1-cplus-ad7a0ff089f4/README.md) contains the original parsed capture, views, assessments, adapter result and binding, build identity and checksum manifests. Receipt excerpts are derived, not original admission inputs. This shared subset is for inspection, not CLI replay; replay requires a complete retained work root. Unsigned hashes do not authenticate producer custody. The [December 9 review evidence](experiments/g1/evidence/g1-cplus-db3c1d041d16/README.md) is a separate verified subset for openSVF v1.4.0.

The [November 26 handoff](docs/experiments/g1-engineering-handoff-20261126.md), [baseline transition](docs/gates/g0-to-g1-baseline-transition-20261126.md) and [historical transcript](docs/experiments/g1-local-replay-observation-log-20261126.md) preserve the earlier PoC-local run. Its 10-15 s second window and passive request are not the consolidated December 3 experiment. The [G1 implementation and review PR #6](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/pull/6) was merged after final maintainer review. Issues #2-#4 remain open for broader evidence-contract, observability and recovery-policy questions.

## Original proposed gate plan

| Gate | Purpose | Exit evidence |
| --- | --- | --- |
| **G0 · Feasibility** | Confirm source behavior, blockers, and native execution boundaries | Traceable audit; upstream enablers identified |
| **G1 · Evidence contract** | Agree on actual fields, provenance, temporal model, validation, and recovery criteria | Reviewed minimal bundle and assessment contract |
| **G2 · Native instrumentation** | Qualify simulator enablers and capture producer-owned observations | Repeatable execution and evidence export |
| **G3 · Experiments** | Execute A, B, and C and evaluate them independently | Reproducible case-by-case assessments |
| **G4 · Independent review** | Challenge claims, omissions, malformed input, and reproduction steps | Reviewed negative tests and evidence |
| **G5 · Engineering Story** | Explain the question, investigation, surprises, limits, and results | Mutually reviewed public narrative |

This is the original investigation plan, not a current completion register. G0 source feasibility and the bounded G1 reference experiment have been reviewed for publication; the proposed general G1 Evidence Bundle and downstream gates are **not** thereby approved or completed. Gate completion remains evidence-based. An identified blocker can be a valid G0 finding; it is **not** proof that later experiments work.

## Historical decisions and open design questions

Issue #1 records the G0 baseline. Issues #2–#4 retain broader design questions outside the completed PoC. The experiment establishes neither a reusable Evidence Bundle specification nor a general recovery policy.

1. [G0 · Source audit and upstream blockers (closed)](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/issues/1)
2. [G1 · Minimal Evidence Bundle v0.1](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/issues/2)
3. [G1 · TM-listener observability and HK decoding](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/issues/3)
4. [G1 · Recovery criteria and A/B/C contrast](https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/issues/4)

The [initial concept note and experimental design proposal](docs/proposals/README.md) are **historical discussion drafts**, not approved results. The index provides exact PDF fingerprints and historical provenance. Please review the issues against current source revisions before treating a design assumption as an implementation requirement.

## Collaboration principles used in the PoC

- **Joint design and mutual review.** Decisions affecting the shared boundary are made in the open, with both sides able to challenge them.
- **Evidence before claims.** Distinguish demonstrated source behavior, tested runtime behavior, interpretations, and unverified hypotheses.
- **Preserve provenance.** Keep source revisions, campaign reports, raw/native observations where available, fault schedules, and transformation records traceable.
- **No silent scope expansion.** Upstream modifications stay in their respective projects and follow their maintainers' review processes.
- **No automatic resumption.** The assessment is a bounded experimental conclusion, not an operational flight-authority command.
- **No private project dependencies.** This public PoC is independent of internal planning repositories and employer materials.

## Related projects

- [OrbitFabric](https://github.com/OrbitFabric/orbitfabric)
- [OrbitFabric Reference Mission](https://github.com/OrbitFabric/orbitfabric-reference-mission)
- [OrbitFabric × openOBSW/openSVF adapter](https://github.com/OrbitFabric/orbitfabric-openobsw-opensvf-adapter)
- [openOBSW](https://github.com/lipofefeyt/openobsw)
- [openSVF](https://github.com/lipofefeyt/opensvf)

## Collaboration and licensing

This repository adopts the **[Apache License, Version 2.0](LICENSE)** for project-owned material. This is aligned with [OrbitFabric](https://github.com/OrbitFabric/orbitfabric) and [openSVF](https://github.com/lipofefeyt/opensvf) and supports collaborative, reusable PoC code with explicit licensing terms.

The historical discussion drafts in [`docs/proposals/`](docs/proposals/README.md) remain unmodified and retain their attribution and provenance; this license does not transfer third-party copyright or override any separately stated rights. Third-party code must keep its applicable license and notices. Decisions on contribution boundaries and upstreaming remain subject to joint review.

A license choice does **not** by itself approve an implementation, establish an Evidence Bundle contract or authorize a recovery conclusion.
