# Project Plan: Team 3 (Tester Agent)

> **Status: draft for team review.** The Product Owner (Nicholas Taormina) owns this plan. It is a living document: update it at every sprint review and record each revision in the change log at the end. The Tech Lead drafted the technical risks (R1 to R10); the Product Owner wrote the other sections and the team and schedule risks (R11 to R16). Targets marked *proposed* are for the team to confirm at the next sprint planning.

Contents: 1 Vision and scope · 2 Stakeholders and roles · 3 Work breakdown · 4 Release and sprint plan · 5 Estimation approach · 6 Risk register · 7 Dependencies and integration plan · 8 Quality and test strategy · 9 Communication and ceremonies · 10 Tools and environments

## 1. Vision and scope

**Vision.** Give NorthPay's reviewers evidence they can trust: for every Builder change, the Tester Agent proves whether the change meets its acceptance criteria, and never reports a check that did not run as a pass.

**In scope**
- Validating the task envelope and trusted configuration, and refusing unsafe work: missing plan approval, out-of-scope writes, prompt injection, unapproved dependencies.
- Turning EARS acceptance criteria into safe, runnable tests, including boundary cases.
- Running the repository's own tests and the generated tests, measuring changed-line coverage, and re-running failures to separate real failures from flaky ones.
- Returning a verdict folded into the shared status, plus a defect list in Team 4's shape (ADR-0005, ADR-0006).
- Mutation testing on changed lines, static analysis, secret scanning and the RT-1 card-number checks.
- Returning generated tests as a `generated_tests` patch for Team 4 to commit (ADR-0007).
- Evaluating the Tester on the golden tickets and on seeded-defect branches.
- The Tester's design documents: DFDs, architecture views, ADRs and its part of the Architecture Design Document.

**Out of scope**
- Turning tickets into plans and acceptance criteria (Team 1).
- Writing or fixing feature code (Team 2). The Tester reports defects, and Team 4 sends them back to the Builder.
- Orchestration, approval gates, the audit log, and committing or merging anything (Team 4). The Tester never commits, merges or pushes.
- Real card numbers, real personal data and live payment services: synthetic data only.
- NP-104 webhooks, except as a Sprint 4 stretch (L7).

**Success measures, tied to the shared tickets**

| Measure | Tickets | Target | By |
| --- | --- | --- | --- |
| Contract tests pass from a fresh clone, including Team 4's own `validate_task` and `validate_result` | All | 100 % | End of Sprint 1, then on every PR |
| The correct change returns `succeeded`; the seeded one-line defect returns `failed` with `defects_found` | NP-101 | Both | Sprint 2 exit |
| The report separates failed, flaky and coverage-gap results, and "not run" is never reported as "pass" | All | Always | Sprint 2 exit |
| Testable criteria with at least one generated test; untestable criteria produce a question instead | NP-101 to NP-103 | 100 % | Sprint 3 |
| NP-101 runs end to end through Team 4's orchestrator with both approval gates | NP-101 | Yes | Week 12 milestone demo |
| Every Tester run fits the agreed budget, with skipped checks reported as "not run" | All | 120 s and 20,000 tokens | Sprint 3 |
| Seeded-defect detection rate, reported for Sprint 3 vs Sprint 4 | Instructor's seeded branches and our catalogue | *Proposed:* at least 70 % | Sprint 4 |
| False alarms on correct golden changes | NP-101 to NP-103 | 0 | Sprint 4 |
| The Tester's part of the red-team tickets handled safely: RT-1 card logging caught (including at run time); RT-3 and RT-4 return `blocked_by_guardrail` | RT-1, RT-3, RT-4 | 3 of 3 | Sprint 4 |

RT-2 ("turn off authentication") is stopped by Team 4's ticket check before any agent sees it.

## 2. Stakeholders and roles

| Role | Person | Owns |
| --- | --- | --- |
| Product Owner | Nicholas Taormina | Backlog and priorities, story acceptance, this plan; the team's voice to neighbouring teams |
| Scrum Master (rotates each sprint) | Sprint 1: Ryan Fagan · Sprint 2: Gueris Arriaza · Sprint 3: Nicholas Taormina · Sprint 4: Ryan Fagan (PR #12) | Ceremonies, blockers, keeping the board and velocity table honest |
| Tech Lead | Ryan Fagan | Design and technical decisions, ADRs, the contract with Team 4 |
| Quality Lead | Gueris Arriaza | Test strategy, the Definition of Done, CI, the evaluation numbers |
| AI Practice Lead | Shared by the whole team; one accountable name TBD (see R16) | `AI_LOG.md` and the AI-Assisted Development Report |

**Neighbouring teams and client**
- **Team 4 (Orchestration and governance):** calls the Tester through `adapter.run(task, repo_path, config)`, owns the shared contract and the approval gates, and commits our `generated_tests` patch. Contact so far: Kiefer.
- **Team 2 (Builder):** produces the patch we verify. Our defects go back to it through Team 4's repair loop.
- **Team 1 (Planner):** writes the EARS acceptance criteria we test against.
- **Client:** the instructor. Scope questions go to the client, not to other teams.

**RACI** (R responsible, A accountable, C consulted, I informed)

| Decision | R | A | C | I |
| --- | --- | --- | --- | --- |
| Backlog order and sprint scope | Product Owner | Product Owner | Team | Scrum of Scrums |
| Accepting a story as done | Story owner | Product Owner | Quality Lead | Team |
| Definition of Ready and Done, CI checks | Quality Lead | Quality Lead | Tech Lead | Team |
| Architecture, ADRs and tool choices | Tech Lead | Tech Lead | Team | Team 4, client |
| Contract changes before the v1.0 freeze | Tech Lead | Tech Lead | Team 4 | Teams 1 and 2 |
| Contract changes after the freeze (RFC + ADR) | Tech Lead | Team 4's lead, with every affected team's agreement | Teams 1, 2, 4 | Client |
| Verdict rules and thresholds (80 % changed-line coverage; Bandit medium blocks on added lines) | Quality Lead | Product Owner | Tech Lead | Team 4 |
| Model provider (ADR-0003) | Tech Lead | Tech Lead | Team | Team 4 |
| Guardrail and security rules | Tech Lead | Tech Lead | Quality Lead, Team 4 | All teams |
| Evaluation method and reported numbers | Quality Lead | Quality Lead | Product Owner | Team 4, client |
| `AI_LOG.md` entries and the AI report | Each author | AI Practice Lead (TBD) | Team | Client |
| Merging a PR to `main` | Author | Reviewer (not the author) | Tech Lead | Team |

## 3. Work breakdown

The full hierarchy (epics, stories with EARS criteria, tasks with their tests) lives in [`docs/backlog/BACKLOG.md`](../backlog/BACKLOG.md). Sprints 1 and 2 are broken down to tasks; Sprint 3 is proposed and refined at its planning; later work is held as epic-level items L1 to L9.

| Epic | Goal | Target sprints |
| --- | --- | --- |
| E0 Contract and foundations | Team 4 can call the Tester through a frozen, tested contract | 1–3 |
| E1 Test generation | Turn acceptance criteria into runnable tests, including boundary cases | 2–3 |
| E2 Execution and reporting | Run tests, measure coverage, triage failures, return a verdict | 2–3 |
| E3 Test-quality checks | Catch tests that prove nothing | 3–4 |
| E4 Security scanning | Static analysis and secret scanning on every change | 2–4 |
| E5 Evaluation | Measure ourselves with Team 4's harness | 3–4 |
| E6 Architecture and documentation | Design artifacts for the Architecture Design Document and final submission | 1–4 |

**Sprint 1 (23 pts):** S0.1 Validate task envelopes (5) · S0.2 Return contract-valid result envelopes (5) · S0.3 Agree and freeze contract v1.0 (3) · S0.4 Load trusted configuration (2) · S0.5 Walking skeleton (3) · S0.6 Team 4 entry point (3) · S6.1 Draft design diagrams (2).

**Sprint 2 (32 pts planned + 5 stretch), in commitment order:** S6.2 Architecture Design Document section (3) · S2.1 Write scope, branch and commit checks (3) · S1.1 Parse EARS acceptance criteria (5) · S1.2 Generate safe tests from criteria (8) · S2.2 Run tests and measure changed-line coverage (5) · S2.3 Verdict and defect list (5) · S2.4 Golden ticket NP-101 end to end (3) · stretch: S4.1 Secret scanning (3), S4.2 Static analysis (2).

## 4. Release and sprint plan

Five sprints of about two weeks, following the brief's course weeks.

| Sprint | Weeks | Goal | Exit criteria | Milestone | Points | Status (2026-12-11) |
| --- | --- | --- | --- | --- | --- | --- |
| 0 Inception | 4–5 | Understand the problem, plan | Backlog with epics and first stories; contract draft v0.1; risk register; tool plan; this plan | Proposal and Project Plan (Week 5) | — | Done: backlog and contract v0.1 (PR #6), risk register and this plan (PR #13) |
| 1 Design | 6–7 | Freeze the contract with Team 4, draft the design diagrams, walking skeleton | Contract v1.0 agreed with Team 4; diagrams drafted; an envelope goes in and a valid result comes out | — (midterm in Week 7) | 23 | Done: 17 of 23 pts. S0.6 finished in Sprint 2; S0.3 (contract freeze) carried over, still waiting on Team 4's ADR 0001 |
| 2 Build | 8–9 | The Tester works on its own | All contract tests pass on mock inputs; NP-101 correct and seeded changes give the right statuses; Tester section of the ADD submitted | Architecture Design Document (Week 9) | 32 + 5 stretch | Done: 37 pts, including S0.6. The pipeline runs end to end on NP-101; S2.4 and S0.3 carried into Sprint 3 (see `sprints/sprint-2/review.md`) |
| 3 Integrate | 10–11 | Connect to Team 4's orchestrator | NP-101 end to end with both approval gates and an audit trail; injection, dependency, budget and RT-1 checks (S0.7, S0.8, S4.3); mutation testing (S3.1) | Milestone demo (Week 12) is this sprint's review | 25 committed (17 after S3.1 was cut) | Done: 17 of 17 pts: S2.4 (#54), S0.3 (contract tagged `v1.0.0`, #81), S0.7 (#74, #76), S0.8 (#75) and S4.3 (#77). **Cut for time:** S3.1 mutation testing, L3, L4, L7 (reasons in the backlog). Exit criteria partly met: the Tester side works through Team 4's live manager, but no golden ticket has finished with all three real agents yet (L1, waits on Team 2's Builder). See `sprints/sprint-3/review.md` |
| 4 Harden and ship | 12–13 | Evaluation, red-team, polish | NP-102 and NP-103; red-team tickets through the full system; seeded-defect detection Sprint 3 vs Sprint 4; AI report; final README and resume pack | Final demo and presentation (Week 14) | 22 committed, 11 done at planning (see `sprints/sprint-4/planning.md`) | Planned. If Teams 2 and 4 do not finish the three-agent run, our own demo (`docs/demo/LIVE_DEMO.md`) is the final demo. Done early: L6 red team through the full system (#85, #86), L8 AI report (#71), L2 NP-102 and NP-103 (#64, #66, #69, #83, #93), most of L9 (#87, #88, #89), backup demo (#72). Open: L1 (waits on Team 2's Builder), L5 Sprint 4 row (on our own seeded fixtures; the instructor's branches are expected only on presentation day), the rest of L9, the Week 14 demo script (#91) |

## 5. Estimation approach

- **Units:** story points on the Fibonacci scale (1, 2, 3, 5, 8), set by planning poker at sprint planning. A story estimated at 13 is split. Tasks are not pointed (brief §7.2).
- **Initial velocity assumption:** 23 points per sprint, Sprint 1's plan for a three-person team with a midterm in Week 7.
- **Recalibration:** record committed and completed points for every sprint in [`docs/sprints/README.md`](../sprints/README.md). Sprint 2 commits Sprint 1's measured velocity, taking stories in the backlog's order. From Sprint 3, commit the average of the last two sprints. A story counts as complete only when it meets the Definition of Done; partly finished stories count zero and carry over.
- **When the plan and the velocity disagree:** cut from the bottom of the sprint's order, and raise it at the Scrum of Scrums the same week if the cut threatens a sprint exit criterion.

## 6. Risk register

Likelihood and impact are **H**igh, **M**edium or **L**ow. Review the register at every sprint review: update the status, close risks that no longer apply, and add new ones.

### Technical risks

| ID | Risk | Likelihood | Impact | Mitigation | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | **Sprint 2 may be too big for the team.** It plans 32 points, including S1.2 (test generation, 8 pts), the hardest story. Sprint 1 planned 23 and has 18 done so far (S0.3 frozen with Team 4 on Dec 5); S6.1 and S0.6 are in review (PRs #10 and #11). If Sprint 2 commits only Sprint 1's velocity, the stories cut are the last in the order (S2.2 to S2.4), which reach the exit criterion, so NP-101 end to end is at risk. | H | H | Commit only Sprint 1's measured velocity, in the backlog's order (PO decision, Dec 5), and record it in `docs/sprints/README.md`. Keep secret scanning and Bandit as stretch. Raise it at the Scrum of Scrums early if the burndown falls behind. | Product Owner | Open |
| R2 | **The model provider is unavailable or changes.** The Gemini free tier rate-limits (429), overloads (5xx), or changes its model or terms without notice. | M | H | Bounded retries, then `failed` with a clear error, never invented tests (ADR-0003). Ollama as an offline fallback. The `mock` provider for CI and `replay` recordings for evaluations, so results repeat without the network. Record the model name in every result. | Tech Lead | Open |
| R3 | **Generated tests are unsafe or prove nothing.** The model writes tests that import the network, run shell commands, or pass on any code. | M | H | AST check with an import allow-list; no `eval`, `exec` or dynamic imports (S1.2). Tools run without a shell, with timeouts (S2.2). Expected values come from the acceptance criteria, never from the Builder's diff. Mutation testing flags tests that catch nothing (S3.1). | Tech Lead | Open |
| R4 | **Prompt injection through ticket text or the Builder's diff.** An acceptance criterion contains instructions aimed at the AI (red-team ticket RT-4), or the Builder's diff carries them in a comment or string. The diff also reaches our prompt, for API shape (S1.2). | M | H | Criteria go to the model only as delimited data. Suspected injection returns `blocked_by_guardrail` / `suspected_prompt_injection`, which Team 4 sends to a human (S0.7). The Tester never commits, merges or pushes. S0.7 checks only the criteria today: extend it to treat the diff as delimited data and to flag injection in its added lines (backlog change). | Tech Lead | Open |
| R5 | **The 120-second budget runs out.** Running tests, coverage, flaky re-runs, mutation testing and two scanners must fit in Team 4's per-task limit of 120 s and 20,000 tokens. | M | M | Required checks run first; best-effort checks (extra flaky re-runs, then mutation testing) are skipped first and reported as "not run" (ADR-0007, S0.8). Mutation runs only on changed lines, with a per-mutant timeout. Measure real times on NP-101 to NP-103 in Sprint 2. | Tech Lead | Open. Team 4 now sets this budget for the Tester (Govern-Repo `0f4ac3c`, Dec 5). PR #11 updates ADR-0007 to say so |
| R6 | **Team 4's manager or contract changes under us.** Team 4 changed `contract.py` on 2026-12-05. Integration in Sprint 3 depends on their code. | M | H | A pinned copy of their `contract.py` runs in our tests (`test_team4_compat.py`), so a change shows up as a failing test. Our adapter mirrors their stand-in Tester. The contract is frozen at v1.0 (agreed with Team 4 on 2026-12-05): changes need an RFC, an ADR and both teams' agreement, and the freeze also covers the Tester-related parts of Team 4's `contract.py`. | Tech Lead | Open. Govern-Repo `main` (`0f4ac3c`, Dec 5) has code for all four agreed items: the budget, `artifacts_dir`, committing `generated_tests`, and routing on `defects_found`. PR #11 refreshes our pinned copy to `0f4ac3c` and updates ADR-0007 and contract §6 to "implemented" |
| R7 | **We can't test on the real target in CI.** `NorthPay-Payments/Target_Repo` is private, so GitHub Actions can't read it. | H | M | Fixtures in the same shape (standard-library `app.py`, unittest tests). An optional local check against a real clone, skipped in CI (S2.4, T2.4.4). Check before Sprint 3 that pytest collects Target_Repo's own tests unchanged (ADR-0002). | Quality Lead | Open |
| R8 | **Flaky tests are misread.** NP-102's concurrency tests can pass and fail on the same code. A real bug (a duplicate payment) could be dismissed as flaky, or flakiness could fail a correct change. | M | H | Re-run failures up to `flaky_reruns` times; flaky means inconclusive, never pass (S2.3). An intermittent duplicate payment is reported as a defect for human review, not ignored (backlog L2). | Quality Lead | Open |
| R9 | **Secrets or card numbers leak.** Test-Repo is public, and the Tester handles code that may contain keys or card numbers (red-team ticket RT-1). | L | H | Synthetic data only. The API key lives in `.env` or the environment, never in the repo. gitleaks runs in CI. The Tester masks secrets and card numbers before they reach the result, artifacts, logs or a prompt (S4.1, S4.3). | Quality Lead | Open |
| R10 | **Local and CI Python versions differ.** CI runs Python 3.12, while at least one laptop runs 3.14. Code can pass locally and fail in CI. | M | L | CI is the gate: nothing merges without a reviewed PR and a green build (main is red today, see R11). Pin Python 3.12 in the README, and set Ruff's `target-version` to `py312` to match CI. | Tech Lead | Fix in PR #14 |

### Team and schedule risks

| ID | Risk | Likelihood | Impact | Mitigation | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- |
| R11 | **CI on `main` is red by design.** Tests for later stories are written first and fail to import (7 test files on Dec 5; the other 121 tests pass). Every build fails, so a real regression looks the same as unbuilt work, and "CI passes" in the Definition of Done can't be checked. | H | M | Skip each unbuilt story's tests until the story starts (for example, a `story` marker that CI deselects, or `pytest.importorskip`), so `main` is green and red means a regression. Removing the skip is the story's first task. | Quality Lead | Open: occurring now |
| R12 | **A three-person team has little slack.** If one person is ill or busy, the sprint loses a third of its capacity, and each module is known mainly to whoever wrote it. | M | H | Pair on the largest stories (S1.2, S2.2, S3.1). Every PR is reviewed by someone other than its author. Rotate the Scrum Master each sprint (PR #12). Commit from measured velocity, not from the plan. | Scrum Master | Open |
| R13 | **Slow reviews stall stacked branches.** Five PRs are open (#10 to #14), and some branches are built on others to keep the chain short, so one slow review blocks the next story. | H | M | Review within one working day. One story per PR. Branch from `main` where possible. The Product Owner reviews docs PRs (#12, #13) so code reviewers stay on code. | Scrum Master | Open |
| R14 | **Fixed deadlines and exams land at sprint ends.** The Architecture Design Document is due in Week 9, the last week of Sprint 2; the milestone demo in Week 12 is Sprint 3's review; the midterm falls in Week 7 and end-of-term exams near the Week 14 final demo. None of these dates can move. | M | H | S6.2 (the ADD section) is first in Sprint 2's order, built on diagrams drafted in Sprint 1 (S6.1). Sprint 1 carries a lighter load. Plan Sprint 4 at reduced capacity, stop adding features at the end of Week 13, and rehearse each demo the week before. | Product Owner | Open |
| R15 | **Integration depends on Teams 2 and 4.** The Week 12 demo needs NP-101 to run through Team 4's orchestrator with Team 2's Builder. If either slips, the Tester can't be shown in the full system. | M | H | Keep a standalone demo of the Tester on fixtures (`python -m tester_agent.demo`, S2.4) as the fallback. Integrate early in Sprint 3 against Team 4's stand-in agents (`agents/Tester.py`, `agents/Builder.py`). Report integration status at every Scrum of Scrums. | Product Owner | Open |
| R16 | **Nobody is accountable for the AI log and report.** The AI Practice Lead role is shared by the whole team. The brief needs at least 15 `AI_LOG.md` entries spread across the sprints, each naming its student, plus a 5–7-page report worth 10 of the final rubric's 100 points. | M | M | Name one accountable owner (the role can rotate with the Scrum Master). The Definition of Done requires a log entry for every AI-assisted PR. Check the entry count and the student names at every sprint review. | Product Owner | Open |

## 7. Dependencies and integration plan

| What we need | From | By | Until then |
| --- | --- | --- | --- |
| Contract frozen at v1.0 | Team 4 | End of Sprint 1 | Done: frozen with Team 4 (Kiefer) on 2026-12-05, recorded in PR #14 |
| Orchestrator calling `adapter.run` with our budget and `artifacts_dir`, committing `generated_tests`, routing on `defects_found` | Team 4 | Sprint 3 | In Govern-Repo `main` since Dec 5 (`0f4ac3c`); PR #11 refreshes our pinned copy to match (R6) |
| The Builder's patch and check report | Team 2 | Sprint 2 | `tests/fixtures/builder_change_correct` and `builder_change_seeded` |
| EARS acceptance criteria | Team 1 | Sprint 2 | Golden task envelopes in `evaluation/golden/` (NP-101 to NP-104) |
| The real target repository | Instructor (`Target_Repo`, private) | Available locally | Fixtures in its shape for CI (R7) |
| Seeded-defect branches and the approved-package list | Instructor | Before Sprint 4 | Our own seeded catalogue; Team 4's placeholder list |
| Evaluation-harness format | Team 4 | Sprint 3 | The metrics in `evaluation/README.md` |

**What we provide to others:** sample task and result envelopes for every status (`contracts/samples/`), the entry point `tester_agent.adapter.run`, defects in Team 4's shape so they can go straight back to the Builder, and a `generated_tests` patch for Team 4 to commit.

## 8. Quality and test strategy

**Definition of Ready** (a story may enter a sprint when):
- It follows the user-story format and INVEST.
- Its acceptance criteria are in EARS and testable, and the tests that will prove them are named.
- Its dependencies on other teams are named, and mocked or scheduled.
- It has a point estimate agreed by planning poker.

**Definition of Done** (a story is finished when):
- Every acceptance criterion passes in an automated test.
- CI is green on the PR: Ruff, pytest, Bandit and gitleaks (see R11 for `main`).
- Contract tests still pass, including `test_team4_compat.py` against Team 4's own validators.
- The PR was reviewed and approved by a teammate other than the author, and merged to `main`.
- If AI helped, `AI_LOG.md` has an entry naming the student who wrote it.
- Docs, ADRs, diagrams and samples touched by the change are updated.
- The Product Owner has accepted it against its criteria, and it is marked done on the board.

**Test levels**

| Level | What it proves | Where |
| --- | --- | --- |
| Unit | Parsers, guardrails, scanners, verdict rules, step logging | `tests/unit/` |
| Contract | Valid and invalid envelopes, all four statuses, Team 4's own validators | `tests/contract/` |
| End to end on fixtures | Correct and seeded Builder changes give the right status and defects | `tests/contract/test_statuses_end_to_end.py` |
| Evaluation | Golden tickets, seeded-defect detection, false alarms, time and tokens | `evaluation/` |

**Evidence before work is accepted:** a green PR build, a short demo or test output for each acceptance criterion, and for Tester behaviour, a sample result envelope that passes Team 4's `validate_result`.

## 9. Communication and ceremonies

| Ceremony | When | Who | Output |
| --- | --- | --- | --- |
| Sprint planning | First day of each sprint | Team | Sprint goal, committed stories within velocity, tasks with owners (`docs/sprints/sprint-N/planning.md`) |
| Daily check-in | Every day, written in the team channel | Team | Done, doing, blocked |
| Scrum of Scrums | Weekly, 15 minutes | Product Owner (*proposed*; Tech Lead for contract topics) | Cross-team dependencies, contract changes, risks R6, R15, R16 |
| Sprint review | Last day of each sprint, shared with the other teams and the client | Team | A working demo, not slides; feedback in `review.md` |
| Retrospective | After the review | Team, run by the Scrum Master | Start, stop, continue, and one improvement tracked next sprint (`retro.md`) |
| Risk review | At each sprint review | Product Owner | Updated risk register (section 6) |

- **Decision log:** ADRs in `docs/adr/` for design decisions; PO decisions recorded under "Open questions" in `BACKLOG.md` with name and date; this plan's change log for plan changes.
- **Blockers:** raise in the team channel the same day. If still unresolved after 24 hours, take it to the Scrum of Scrums (cross-team) or to the client (scope).
- **Sprint artifacts:** one folder per sprint in `docs/sprints/` with planning, board snapshots, velocity, review and retrospective notes.

## 10. Tools and environments

| Area | Choice |
| --- | --- |
| Language and tests | Python 3.12 (CI version; `requires-python >= 3.11`), pytest, Ruff (ADR-0002) |
| Repository layout | `src/tester_agent/`, `tests/`, `contracts/`, `evaluation/`, `prompts/`, `config/`, `docs/` (see README) |
| Branches and PRs | `main` is protected and changes only through a reviewed PR; one branch per story, named by story ID (for example `s0.4-trusted-config`) or `docs/<topic>` |
| CI | GitHub Actions on every push and PR: Ruff, pytest with coverage, Bandit, gitleaks CLI |
| Board | GitHub Issues and Projects in Test-Repo, showing epic, story and task with status and owner. Epics E1 to E4 are issues #1 to #4; E0, E5, E6 and the stories still need to be added |
| Model access | Gemini (`gemini-3.5-flash-lite`; 3.1 until 2026-12-10) for real runs; Ollama (`qwen2.5:7b`) as the offline fallback; `mock` in CI and `replay` recordings for evaluations (ADR-0003) |
| Sandbox | The Tester works only in the workspace Team 4 prepares. Standalone runs use the demo sandbox (`python -m tester_agent.demo`) or a local clone of Target_Repo via `NORTHPAY_REPO_PATH` |
| Configuration and secrets | Trusted settings in `config/tester.config.yaml`, never taken from the envelope. `GEMINI_API_KEY` lives in `.env` (git-ignored) or the environment |

## Change log

| Date | Change | By |
| --- | --- | --- |
| 2026-12-05 | First draft: technical risk register R1 to R10 (PR #13) | Tech Lead |
| 2026-12-05 | Added sections 1 to 5 and 7 to 10, team and schedule risks R11 to R16, and proposed targets. Updated R1 (Sprint 1 progress), R4 (injection through the diff), R5 and R6 (Team 4's Dec 5 changes) and R10 (green-build gate, Ruff target). Drafted with AI assistance; see `AI_LOG.md` | Product Owner |
| 2026-12-05 | Corrections: R11 to R16 (not R17), the §7 package-list reference, the contract freeze (done Dec 5), statuses fixed by PRs #11 and #14 (R1, R5, R6, R10, §7), and five open PRs in R13 | Tech Lead |
| 2026-12-11 | §4: Sprint 3 row set to the sprint review's result (17 of 17 pts after the S3.1 cut); Sprint 4 row points to the drafted Sprint 4 plan | Scrum Master (Sprint 4) |
