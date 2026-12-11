# Tester Agent: Architecture Design Document section

**Status:** Team 3's section for the integrated ADD, describing `v1.0.0` (`b360e5e`, 2026-12-11). `main` differs from the tag only by #93, which names the criterion of each flaky test in the report. Each capability is marked implemented, partly built or not built. Team 4 owns the integrated document and the whole-system views.

## 1. Purpose, responsibilities and boundaries

The Tester checks one Builder change against its acceptance criteria and returns a contract-valid result to Team 4. It generates tests from the criteria with a model, runs them with the project's own tests in an isolated copy of the workspace, measures coverage of the changed lines, scans the change for secrets and risky code, and reports a verdict with defects traced to criteria. A check that did not run never counts as a pass.

Team 4 calls `adapter.run(task, repo_path, config)`. Team 4 owns orchestration, both human gates, the review workspace, commits and merges. **The Tester never writes into the workspace and never commits, merges or pushes**: after a pass it hands its tests back as a patch, and Team 4 commits them (ADR-0007).

## 2. Requirements

**Functional:** validate the task and result envelopes; require recorded plan approval; check the target branch, the commit under test and the test-write scope; ask for clarification when a criterion is not testable; generate safe tests traced to criteria; run them and the existing tests; measure changed-line coverage; scan for secrets and risky code; decide a verdict; return defects, reports and the tests patch.

**Nonfunctional:** fail closed (a missing approval, check or isolation stops the run); treat criteria, workspace content and model output as untrusted data; never expose secrets or card data (findings are masked, only synthetic data goes to the model); stay within allowed paths; log every step; stay within the 20,000-token, 120-second budget (enforced, ADR-0007); keep the frozen interface.

## 3. Data-flow diagrams

- [Level 0: context](../diagrams/dfd-level0.md): Team 4, the model provider, settings and recordings, the review workspace, artifacts and the step log, with flows F1–F8.
- [Level 1: decomposition](../diagrams/dfd-level1.md): seven processes and an internal sandbox store, balanced with Level 0.

| Level 1 process | Modules (under `src/tester_agent/`) | Status |
| --- | --- | --- |
| 1 Validate envelope | `adapter.py`, `contract/` | Implemented |
| 2 Check guardrails | `guardrails/preflight.py`, `guardrails/scope.py`, `generation/criteria.py`, `tools/git.py` | Implemented, including injection screening (S0.7, #76) |
| 3 Generate tests | `generation/generator.py`, `llm/clients.py`, `prompts/test_generation.v5.md`, `support/tester_http.py`, `budget.py` | Implemented (Gemini, mock, replay); Ollama not built |
| 4 Run tests and measure coverage | `tools/sandbox.py`, `execution/` (including failure attribution, #78) | Implemented (Linux and WSL2) |
| 5 Scan for secrets and risks | `security/` (including card logging, #77), `guardrails/dependencies.py` (#74) | Implemented |
| 6 Run mutation tests | `quality/mutation.py` | Cut (S3.1, 2026-12-10); reported as `not_run` |
| 7 Decide verdict and report | `reporting/`, `pipeline.py` | Implemented |

## 4. Capability and technology architecture

[Capability and technology views, with memory design](../diagrams/architecture.md). The Tester is a Python 3.11+ package (`tester_agent`) with Pydantic v2, PyYAML, pytest and pytest-cov, Bandit and Gitleaks (8.24); Gemini is called over HTTPS with the standard library.

## 5. Sequence

[One Tester call from Team 4's manager](../diagrams/sequence-tester.md), including what Team 4 does with each status.

## 6. Technology choices and decisions

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](../adr/0001-record-architecture-decisions.md) | Record decisions as ADRs | Accepted |
| [0002](../adr/0002-python-pytest-toolchain.md) | Python with pytest and pytest-cov | Proposed |
| [0003](../adr/0003-model-provider.md) | Gemini as the model, Ollama as a local fallback (not built; L4 cut) | Accepted |
| [0004](../adr/0004-changed-line-mutation-testing.md) | Built-in changed-line mutation; a survivor makes the run inconclusive (#59) | Proposed; not built (S3.1 cut) |
| [0005](../adr/0005-status-vs-verdict.md) | The verdict is folded into the contract status | Accepted |
| [0006](../adr/0006-adopt-team4-contract-shape.md) | Adopt Team 4's contract shape | Accepted |
| [0007](../adr/0007-artifacts-generated-tests-and-budget.md) | Artifacts, the `generated_tests` patch, and budget order | Accepted |

### Runtime AI design

- **Prompt.** A versioned template (`test_generation.v5`) holds the criteria (as delimited data), outlines of the source and test helpers (names and signatures, never bodies), the existing tests the Builder did not change, and feedback from a rejected attempt. Rules: test only the listed criteria; take expected values from the criteria, never from the code; test the opposite case only when a criterion states its outcome; read a value only from a reply known to carry it; one comment naming the criterion above each test; list a criterion that cannot be tested here with a reason.
- **Reply checks.** Paths inside the allowed test roots, valid syntax, allowed imports only, no private names or dynamic code, no name the file never defines or imports (#80), at least one assertion per test, every test traced to a criterion. A rejected reply is retried with the problems as feedback, up to `max_iterations` times and only while the budget's repair gate says the next attempt fits.
- **Providers.** `gemini` (live), `mock` and `replay` (recorded replies, used by tests, CI and offline demos). The API key is read only from `GEMINI_API_KEY`.
- **Measured** on `v1.0.0` (30 live runs, [report](../../evaluation/results/2026-12-11-sprint3.md)): 15/15 seeded bugs caught on the right criterion and 15/15 correct changes passed, about 3,500 tokens and 6 seconds per run. Red team (12 live runs): RT-1, RT-3 and RT-4 caught 3/3 each, and a correct change with an approved package passed 3/3. Prompt history ([2026-12-10 report](../../evaluation/results/2026-12-10-golden-tickets.md)): v4 had 6 false alarms in 15 correct runs; v5's two rule changes removed them.

## 7. Memory, retention and retrieval

See [memory design](../diagrams/architecture.md#memory-design). In short: no memory across runs; the workspace is read only and Team 4 deletes it; the sandbox copy is deleted after the test run; reports, the patch and `steps.jsonl` stay under Team 4's artifact root at `<root>/<run_id>/<task_id>/`, with secret findings masked.

## 8. Security architecture and guardrails

In order, before anything reaches the model:

1. Recorded `PLAN_APPROVAL` for this run (`approval_missing`).
2. No instructions aimed at the agent in the acceptance criteria (`suspected_prompt_injection`, RT-4).
3. Target branch not protected (`protected_branch`); workspace `HEAD` equals Team 4's `base_commit` (`commit_mismatch`); somewhere to write tests (`no_test_write_scope`).
4. Every criterion testable as written (`untestable_criterion`, with questions).
5. Gitleaks over the history since `base_commit` (`secret_history_detected`).
6. A secret scan of the exact text that would go into the prompt (`prompt_source_secret_detected`).
7. No new package outside `approved_dependencies`, in imports on added lines or in requirements files and `pyproject.toml` (`unapproved_dependency`, RT-3). Nothing named in the change is installed.

Then the reply's checks (section 6), and execution only in a network-isolated, scrubbed copy; without isolation nothing runs (`sandbox_unavailable`). Before the tests run (ADR-0007: the scans need nothing from the run), Bandit on the changed Python files (blocking on added lines), a secret scan of added lines, and a check for card fields passed to a log call on added lines. After the tests, a scan of what they printed and logged for card numbers (RT-1). Card findings are critical defects, and numbers are masked in every report.

## 9. Human approval and Team 4 integration

Team 4 records the plan approval and passes it in trusted config; the Tester checks it before anything else. Team 4 routes on status: `succeeded` to the merge gate (after committing the Builder's change and applying `generated_tests.patch`), `failed` / `defects_found` back to the Builder with the defects, `needs_clarification` and `blocked_by_guardrail` to a human, and any other failure stops the ticket. Team 4's manager runs our installed package live; in its 2026-12-10 run, NP-101 to NP-103 reached the Tester and got defect verdicts against Team 4's stand-in Builder.

## 10. Verdict and contract

The [Tester contract](../../contracts/TESTER_CONTRACT.md) is v1.0 as a document; envelopes keep `contract_version` "0.1". Team 4 accepted ADR 0001 on 2026-12-10, and the repository is tagged `v1.0.0` at the freeze (S0.3). Under ADR-0005:

| Situation | Status / first error | Team 4 routing |
| --- | --- | --- |
| Every required check passed | `succeeded` / none | Merge gate |
| A medium or higher defect | `failed` / `defects_found` | Builder repair |
| Required check not passed, flaky test, untested or untestable criterion, changed-line coverage under 80 % | `needs_clarification` / `inconclusive` (or `untestable_criterion` first) | Human |
| Guardrail stop | `blocked_by_guardrail` / the code | Human |
| Tester failure | `failed` / another code | Stop |

Blocking defects come before inconclusive evidence.

## 11. Budget and observability

Each result reports seconds, tokens (summed over attempts) and attempts. `max_iterations` caps attempts. S0.8 enforces the 20,000-token and 120-second budget in ADR-0007's order (`budget.py`): each model call and pytest run is cut to the time left, a repair attempt is made only if the largest attempt so far still fits, the scans run before the tests, extra flaky re-runs are skipped first and reported as not run, and any required step that cannot fit gives `failed` / `budget_exceeded`. Tokens are the provider's counts (a reply without one is noted, never estimated). Measured runs use about a sixth of the tokens and a fifteenth of the time. `steps.jsonl` records each step reached with its outcome; the step names are listed in the [Level 1 DFD](../diagrams/dfd-level1.md#internal-flows).

## 12. Testing and verification

About 1,800 automated tests: unit, contract (schemas and samples, all four statuses end to end) and Team 4 compatibility tests; the NP-101 end-to-end tests run on a recorded Gemini reply, and an optional test runs on a Target_Repo clone. Decision-logic changes are checked with hand mutations. The live evaluation runners measure detection and false alarms on NP-101 to NP-103 (`evaluation/run_golden.py`) and the red-team tickets (`evaluation/run_redteam.py`).

## 13. Implementation status

**Implemented:** contract validation, approval and preflight, testability, Gemini generation with reply checks and feedback, the trusted request helper, untestable criteria, sandboxed execution with changed-line coverage and flaky reruns, injection screening (S0.7), the dependency check (S0.7), Gitleaks, prompt-input and added-line secret scans, Bandit, card-number logging detection (S4.3), failure attribution, the undefined-name check, verdict and reports, the `generated_tests` patch, budget enforcement (S0.8), step logging. **Not built:** mutation testing (S3.1, cut), Ollama. **Proposed:** injection screening of the Builder's diff (S0.9).

## 14. Limitations and open items

1. A crash in a generated test's own code is reported `inconclusive`, never as a product defect (#58, #78); the Tester does not ask the model to repair it after the run (cut, see the backlog).
2. Evaluation used Team 3's own seeded changes, not the instructor's branches or Team 2's Builder (L5 stays open).
3. The sandbox needs Linux or WSL2 for network isolation; elsewhere the Tester refuses to run generated tests.
4. The [Tester-side red-team evidence](../../evaluation/results/2026-12-11-sprint3.md#l6-the-testers-side-of-the-red-team-tickets) is separate from Team 4's full-system run, which blocked all four tickets at intake before any agent ran (#86).
5. No golden ticket finished with all three real agents by the team's cut-off (2026-12-11): no ticket got through all its tasks, because the real Builder failed a later task. The real Builder's changes did reach the Tester in Team 4's runs on 2026-12-11: with all three real agents, NP-102's first task got `needs_clarification` (one flaky test), routed to a human ([log](https://github.com/NorthPay-Payments/Govern-Repo/blob/c5cdb65/demo_all_real3.txt)); with Team 4's stand-in Planner, the Tester passed the first task of NP-101 and of NP-102, and Team 4 committed those tasks with our generated tests ([log](https://github.com/NorthPay-Payments/Govern-Repo/blob/c5cdb65/demo_real_bt.txt)). In both runs the plan approval was automatic, not a person's, and Team 4's log says the Builder used its mock model (L1, #24).

## 15. References

- ADRs: see section 6.
- [Tester contract](../../contracts/TESTER_CONTRACT.md), [schemas and samples](../../contracts/).
- [Backlog](../backlog/BACKLOG.md), [sprint plans, reviews and retrospectives](../sprints/), [evaluation](../../evaluation/README.md), [AI development log](../../AI_LOG.md), [AI usage note](AI_USAGE_NOTE.md).
