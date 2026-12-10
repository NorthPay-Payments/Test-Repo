# Sprint 2 review

Draft prepared 2026-12-10 by Ryan Fagan for the Scrum Master (Gueris Arriaza) to edit. The points and pull requests come from the repository; what we showed and the feedback were filled in on 2026-12-10 from the pull requests and issues, for the Scrum Master to confirm.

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

- Committed points: no final number was recorded. Planning proposed about 20 to 23 (16 required points plus stretch stories from 21 proposed; `sprint-2/planning.md`).
- Completed points: 37, above the proposed commitment (S6.2, S2.1, S1.1, S4.1, S4.2, S1.2, S2.2, S2.3 and the carried-over S0.6). S2.4 and S0.3 count zero, following the rule that partly finished stories carry over (`docs/plan/PROJECT_PLAN.md` §5).

## Exit criteria (`docs/plan/PROJECT_PLAN.md` §2)

- **The correct change returns `succeeded`; the seeded one-line defect returns `failed` with `defects_found`:** met on the team's fixtures (#47, in CI) and on a local Target_Repo clone (#49, on Linux).
- **The report separates failed, flaky and coverage-gap results, and "not run" is never reported as "pass":** met (#43, #47). Mutation testing is reported as "not run" until S3.1.

## What we showed

- **NP-101 verdicts:** the correct change returns `succeeded` and the seeded one-line defect returns `failed` with `defects_found`, on the team's fixtures (#47) and on a local Target_Repo clone (#49).
- **Team 4's demo on 2026-12-08:** our Tester ran inside Team 4's orchestrator. Real-model runs RT-1 to RT-4 were blocked, because there was no real model client yet (T2.4.2).

## Feedback received

- **Team 4, 2026-12-08:** their demo run returned `needs_clarification`. Led to #51 and to the empty-test fix (#53, #54).
- **Team 4, pip install:** the configuration files were missing from an installed package. Fixed in #22.
- **Team 4 (Kiefer), 2026-12-10:** the history scan failed with Ubuntu's Gitleaks 8.16, and a plain install could not run tests. Fixed in #55 (minimum Gitleaks 8.19.1) and #56 (pytest as a runtime dependency); the 404 false fail found while checking was fixed in #57. This came after the sprint's work and is listed here because it answers the demo.

## Carry forward

- **S2.4:** T2.4.2 (a real-model recording for replay) and measured tokens in `metrics`. Both need a real model client.
- **S0.3:** send Team 4 the condition 5 evidence (#47, #49) and our proposal on the version: "1.0" is the document's version, and `contract_version` in the envelopes stays "0.1". Team 2 still has to confirm `repair_context` (condition 6). Tag `v1.0.0` on freeze day.
- **Tests written ahead:** S0.7 (prompt injection) and S3.1 (mutation testing) each have an end-to-end test waiting.
