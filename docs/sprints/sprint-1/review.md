# Sprint 1 review

Prepared 2026-12-05 by the Scrum Master (Ryan Fagan).

## Stories

| Story | Points | Pull request | State |
| --- | --- | --- | --- |
| S0.1 Validate task envelopes | 5 | #9 | Done |
| S0.2 Return contract-valid result envelopes | 5 | #9 | Done |
| S0.3 Agree and freeze contract v1.0 | 3 | #6, #14 | Done: frozen as v1.0, agreed with Team 4 (Kiefer) on 2026-12-05 |
| S0.4 Load trusted configuration | 2 | #7 | Done |
| S0.5 Walking skeleton | 3 | #8 | Done |
| S0.6 Team 4 entry point | 3 | #11, #22 | Done: Team 4 (Kiefer) confirmed the pip install and import on 2026-12-08 (T0.6.2); #22 fixed the packaged config they found missing |
| S6.1 Draft design diagrams | 2 | #10 | Done |

**Velocity:** 23 points committed, 23 completed. S0.6 closed on 2026-12-08, early in Sprint 2, once Team 4 confirmed T0.6.2.

## What we showed

- **The contract with Team 4.** The Tester adopts Team 4's envelope shape (ADR-0006) and folds its verdict into the shared status (ADR-0005). Team 4 agreed to every request in ADR-0007 and to the routing on `status` and the first error code, and implemented all of it in Govern-Repo commit `0f4ac3c` (2026-12-05): `artifacts_dir`, a 20,000-token and 120-second Tester budget, `needs_clarification` and `blocked_by_guardrail` going to a human, and committing our generated tests.
- **A walking skeleton.** `tester-agent run` and Team 4's `adapter.run(task, repo_path, config)` validate the envelope, check the plan approval, write a step log, and return a result that passes Team 4's own validator. With no checks built yet, the honest result is `needs_clarification` / `inconclusive`.
- **Design drafts.** DFD Level 0 and 1, the capability and technology view, and the Tester sequence diagram (`docs/diagrams/`).

## Feedback and decisions

- **Product Owner (PR #6):** changed-line coverage below 80 % is inconclusive, not fail; a Bandit Medium or High finding on an added line blocks; Sprint 2 cut from 41 to 32 committed points plus 5 stretch; new stories S6.1, S6.2, S0.7, S0.8 and S4.3.
- **Quality Lead (PRs #6, #7):** four contract-test gaps, all fixed; a real bug where an empty config path pointed at the config folder, fixed.
- **Team 4:** see above. Our pinned copy of their `contract.py` (commit `0f4ac3c`) now runs in our tests. It does not update itself: a change on their side only shows up as a failing test after we refresh the copy, or compare it with Govern-Repo, so we check it at the start of each sprint and whenever Team 4 announces a change.

## Not done, carried forward

- ~~Telling Team 4 how to install and import the adapter (T0.6.2).~~ Done 2026-12-08: Team 4 found the default config missing from a pip install, #22 fixed it, and they confirmed it works. In Team 4's `run_demo.py` our real Tester then answers every ticket that reaches it with `inconclusive` until S1.2, S2.2 and S2.3 are built.
- The project plan beyond the technical risks (#13, owned by the Product Owner).
