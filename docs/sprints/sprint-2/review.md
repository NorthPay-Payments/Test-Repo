# Sprint 2 review

Draft prepared 2026-12-10 by Ryan Fagan for the Scrum Master (Gueris Arriaza) to edit. The points and pull requests come from the repository; the committed points, what we showed and the feedback are left for the team to fill in.

## Sprint goal

The Tester passes all contract tests on mock inputs and handles golden ticket NP-101, and the Tester's section of the Architecture Design Document is submitted in Week 9.

## Stories

| Story | Points | Pull requests | State |
| --- | --- | --- | --- |
| S6.2 Tester section of the Architecture Design Document | 3 | #19, #39 | Done. Submission in Week 9: *Scrum Master to confirm* |
| S2.1 Write scope, branch and commit checks | 3 | #32 | Done |
| S1.1 Parse EARS acceptance criteria | 5 | #16, #31, #33 | Done |
| S4.1 Secret scanning | 3 | #17, #29, #30, #45 | Done |
| S4.2 Static analysis | 2 | #18, #28 | Done |
| S1.2 Generate safe tests from criteria | 8 | #35, #37 | Done |
| S2.2 Run tests and measure changed-line coverage | 5 | #38, #46 | Done |
| S2.3 Verdict and defect list | 5 | #36, #43 | Done |
| S2.4 Golden ticket NP-101 end to end | 3 | #40, #41, #44, #47, #48, #49 | Not done: T2.4.1, T2.4.3 and T2.4.4 are done, but T2.4.2 (a real-model recording) waits for a real model client, and `metrics.tokens` is always 0 (acceptance criterion 5). Carried into Sprint 3 |
| S0.6 Team 4 entry point (from Sprint 1) | 3 | #11, #22 | Done 2026-12-08, counts toward Sprint 2 |
| S0.3 Agree and freeze contract v1.0 (from Sprint 1) | 3 | #21, #42 | Not done: Team 4's ADR 0001 stays Proposed. Condition 5 can now be shown (#47, #49) and our pinned copy of their `contract.py` is refreshed (#42); condition 6 (Team 2's `repair_context`) and the version question are still open. Carried into Sprint 3 |

## Velocity

- Committed points: *TBD (planning proposed about 20 to 23)*
- Completed points: 37 (S6.2, S2.1, S1.1, S4.1, S4.2, S1.2, S2.2, S2.3 and the carried-over S0.6). S2.4 and S0.3 count zero, following the rule that partly finished stories carry over (`docs/plan/PROJECT_PLAN.md` §5).

## Exit criteria (`docs/plan/PROJECT_PLAN.md` §2)

- **The correct change returns `succeeded`; the seeded one-line defect returns `failed` with `defects_found`:** met on the team's fixtures (#47, in CI) and on a local Target_Repo clone (#49, on Linux).
- **The report separates failed, flaky and coverage-gap results, and "not run" is never reported as "pass":** met (#43, #47). Mutation testing is reported as "not run" until S3.1.

## What we showed

- TBD

## Feedback received

- TBD

## Carry forward

- **S2.4:** T2.4.2 (a real-model recording for replay) and measured tokens in `metrics`. Both need a real model client.
- **S0.3:** send Team 4 the condition 5 evidence (#47, #49) and our proposal on the version: "1.0" is the document's version, and `contract_version` in the envelopes stays "0.1". Team 2 still has to confirm `repair_context` (condition 6). Tag `v1.0.0` on freeze day.
- **Tests written ahead:** S0.7 (prompt injection) and S3.1 (mutation testing) each have an end-to-end test waiting.
