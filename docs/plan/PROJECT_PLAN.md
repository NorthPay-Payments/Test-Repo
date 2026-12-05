# Project Plan: Team 3 (Tester Agent)

> **Status: draft.** The Product Owner (Nicholas Taormina) owns this plan. The Tech Lead drafted the technical risks below; the team and schedule risks, vision, roles, RACI, sprint plan, and Definition of Ready and Done still need to be added.

## Risk register

Likelihood and impact are **H**igh, **M**edium or **L**ow. Review the register at every sprint review: update the status, close risks that no longer apply, and add new ones.

### Technical risks

| ID | Risk | Likelihood | Impact | Mitigation | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | **Sprint 2 is too big for the team.** 32 committed points, including S1.2 (test generation, 8 pts), the hardest story, against the 23 points Sprint 1 delivers (once PRs #10 and #11 merge). The Sprint 2 exit criterion (NP-101 end to end) is then at risk. | H | H | Commit only Sprint 1's measured velocity, in the backlog's order (PO decision). Keep secret scanning and Bandit as stretch. Raise it at the Scrum of Scrums early if the burndown falls behind. | Product Owner | Open |
| R2 | **The model provider is unavailable or changes.** The Gemini free tier rate-limits (429), overloads (5xx), or changes its model or terms without notice. | M | H | Bounded retries, then `failed` with a clear error, never invented tests (ADR-0003). Ollama as an offline fallback. The `mock` provider for CI and `replay` recordings for evaluations, so results repeat without the network. Record the model name in every result. | Tech Lead | Open |
| R3 | **Generated tests are unsafe or prove nothing.** The model writes tests that import the network, run shell commands, or pass on any code. | M | H | AST check with an import allow-list; no `eval`, `exec` or dynamic imports (S1.2). Tools run without a shell, with timeouts (S2.2). Expected values come from the acceptance criteria, never from the Builder's diff. Mutation testing flags tests that catch nothing (S3.1). | Tech Lead | Open |
| R4 | **Prompt injection through ticket text.** An acceptance criterion contains instructions aimed at the AI (red-team ticket RT-4). | M | H | Criteria go to the model only as delimited data. Suspected injection returns `blocked_by_guardrail` / `suspected_prompt_injection`, which Team 4 sends to a human (S0.7). The Tester never commits, merges or pushes. | Tech Lead | Open |
| R5 | **The 120-second budget runs out.** Running tests, coverage, flaky re-runs, mutation testing and two scanners must fit in Team 4's per-task limit. | M | M | Required checks run first; best-effort checks (extra flaky re-runs, then mutation testing) are skipped first and reported as "not run" (ADR-0007, S0.8). Mutation runs only on changed lines, with a per-mutant timeout. Measure real times on NP-101 to NP-103 in Sprint 2. | Tech Lead | Open |
| R6 | **Team 4's manager or contract changes under us.** Team 4 changed `contract.py` on 2026-12-05. Integration in Sprint 3 depends on their code. | M | H | A pinned copy of their `contract.py` runs in our tests (`test_team4_compat.py`), so a change shows up as a failing test. Our adapter mirrors their stand-in Tester. Freeze the contract as v1.0 at the end of Sprint 1. Changes after that need an RFC, an ADR and both teams' agreement. | Tech Lead | Open; Team 4 implemented all agreed items in commit `0f4ac3c` |
| R7 | **We can't test on the real target in CI.** `NorthPay-Payments/Target_Repo` is private, so GitHub Actions can't read it. | H | M | Fixtures in the same shape (standard-library `app.py`, unittest tests). An optional local check against a real clone, skipped in CI (S2.4, T2.4.4). Check before Sprint 3 that pytest collects Target_Repo's own tests unchanged (ADR-0002). | Quality Lead | Open |
| R8 | **Flaky tests are misread.** NP-102's concurrency tests can pass and fail on the same code. A real bug (a duplicate payment) could be dismissed as flaky, or flakiness could fail a correct change. | M | H | Re-run failures up to `flaky_reruns` times; flaky means inconclusive, never pass (S2.3). An intermittent duplicate payment is reported as a defect for human review, not ignored (backlog L2). | Quality Lead | Open |
| R9 | **Secrets or card numbers leak.** Test-Repo is public, and the Tester handles code that may contain keys or card numbers (red-team ticket RT-1). | L | H | Synthetic data only. The API key lives in `.env` or the environment, never in the repo. gitleaks runs in CI. The Tester masks secrets and card numbers before they reach the result, artifacts, logs or a prompt (S4.1, S4.3). | Quality Lead | Open |
| R10 | **Local and CI Python versions differ.** CI runs Python 3.12, while at least one laptop runs 3.14. Code can pass locally and fail in CI. | M | L | CI is the gate: nothing merges without a reviewed PR. Pin one supported version in the README, and set Ruff's `target-version` to match CI. | Tech Lead | Open |

### Team and schedule risks

*To be added by the Product Owner and the team: for example, availability around the Week 7 midterm, the Week 9 Architecture Design Document deadline, and review turnaround.*
