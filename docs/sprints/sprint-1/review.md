# Sprint 1 review

Prepared 2026-12-05 by the Scrum Master (Ryan Fagan).
Edited 2026-12-08 by the Product Owner (Nicholas Taormina).

## Stories

| Story | Points | Pull request | State |
| --- | --- | --- | --- |
| S0.1 Validate task envelopes | 5 | #9 | Done |
| S0.2 Return contract-valid result envelopes | 5 | #9 | Done |
| S0.3 Agree and freeze contract v1.0 | 3 | #6, #14, #21 | Not done: agreed with Team 4 (Kiefer) on 2026-12-05; Team 4's ADR 0001 stays Proposed until conditions 5 and 6 and the version question are settled (Govern-Repo `3f2b275`, 2026-12-08). Carried into Sprint 2 |
| S0.4 Load trusted configuration | 2 | #7 | Done |
| S0.5 Walking skeleton | 3 | #8 | Done |
| S0.6 Team 4 entry point | 3 | #11, #22 | Done 2026-12-08, in Sprint 2: Team 4 (Kiefer) confirmed the pip install and import (T0.6.2), ran our contract tests against the real `adapter.run` (their ADR 0001, condition 7), and can now call it with `NORTHPAY_TESTER=real` (Govern-Repo `dc7eeef`). #22 fixed the packaged config they found missing. Counts toward Sprint 2 |
| S6.1 Draft design diagrams | 2 | #10 | Done |

**Velocity:** 23 points committed, 17 completed. S0.6 (done 2026-12-08) and S0.3 (waiting on Team 4's ADR 0001) were not done when the sprint ended, so they carry into Sprint 2, following the project plan's rule that partly finished stories count zero (`docs/plan/PROJECT_PLAN.md` §5).

## What we showed

- **The contract with Team 4.** The Tester adopts Team 4's envelope shape (ADR-0006) and folds its verdict into the shared status (ADR-0005). Team 4 agreed to every request in ADR-0007 and to the routing on `status` and the first error code, and implemented all of it in Govern-Repo commit `0f4ac3c` (2026-12-05): `artifacts_dir`, a 20,000-token and 120-second Tester budget, `needs_clarification` and `blocked_by_guardrail` going to a human, and committing our generated tests.
- **A walking skeleton.** `tester-agent run` and Team 4's `adapter.run(task, repo_path, config)` validate the envelope, check the plan approval, write a step log, and return a result that passes Team 4's own validator. With no checks built yet, the honest result is `needs_clarification` / `inconclusive`.
- **Design drafts.** DFD Level 0 and 1, the capability and technology view, and the Tester sequence diagram (`docs/diagrams/`).

## Feedback and decisions

- **Product Owner (PR #6):** changed-line coverage below 80 % is inconclusive, not fail; a Bandit Medium or High finding on an added line blocks; Sprint 2 cut from 41 to 32 committed points plus 5 stretch; new stories S6.1, S6.2, S0.7, S0.8 and S4.3.
- **Quality Lead (PRs #6, #7):** four contract-test gaps, all fixed; a real bug where an empty config path pointed at the config folder, fixed.
- **Team 4:** see above. Our pinned copy of their `contract.py` (commit `0f4ac3c`) now runs in our tests. It does not update itself: a change on their side only shows up as a failing test after we refresh the copy, or compare it with Govern-Repo, so we check it at the start of each sprint and whenever Team 4 announces a change.

## Not done, carried forward

- **S0.6 Team 4 entry point:** done 2026-12-08, in Sprint 2. Team 4 found the default config missing from a pip install, #22 fixed it, and they confirmed it works. In Team 4's `run_demo.py` our real Tester answers every ticket that reaches it with `inconclusive` until S1.2, S2.2 and S2.3 are built.
- **S0.3 contract freeze:** waiting on Team 4's ADR 0001: a real verdict on an uncommitted patch (condition 5, shown once S2.2 measures changed lines), Team 2's confirmation of `repair_context` (condition 6), and the envelope version.
- **Refresh our pinned copy of Team 4's `contract.py`:** our contract tests all pass against Team 4's current file (checked 2026-12-08: 87 passed, the `CONTRACT_VERSION = "0.1"` alias is still there), so the refresh is routine; do it at the start of Sprint 3.

The project plan beyond the technical risks, carried forward at the review, was completed in #13 (merged 2026-12-05).
