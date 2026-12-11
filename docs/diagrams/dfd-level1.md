# DFD Level 1: inside the Tester Agent

**Status:** decomposes process 0 of [Level 0](dfd-level0.md) at `v1.0.0` (`b360e5e`, 2026-12-11). `main` differs from the tag only by #93, which names the criterion of each flaky test in the report; it changes no flow shown here. Solid arrows are implemented; dashed arrows are not built (mutation testing, S3.1, cut on 2026-12-10). Some flows happen inside one Python function; the diagram groups them by responsibility.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 40, "rankSpacing": 75}}}%%
flowchart TB
    ORCH["Team 4 Orchestrator"]
    LLM["Model provider<br/>(Gemini API)"]
    CFG[["D1 Trusted settings<br/>and recordings"]]
    WS[["D2 Review workspace"]]
    ART[["D3 Artifacts directory"]]
    LOG[["D4 Step log"]]
    SBX[["D5 Sandbox copy<br/>(temporary)"]]

    P1(("1<br/>Validate<br/>envelope"))
    P2(("2<br/>Check<br/>guardrails"))
    P5(("5<br/>Scan for<br/>secrets and risks"))
    P3(("3<br/>Generate<br/>tests"))
    P4(("4<br/>Run tests and<br/>measure coverage"))
    P6(("6<br/>Run mutation<br/>tests"))
    P7(("7<br/>Decide verdict<br/>and report"))

    ORCH -->|"F1 task envelope"| P1
    ORCH -->|"F1 repo_path,<br/>trusted config"| P2
    CFG -->|"F2 settings"| P2
    CFG -->|"F2 prompt template,<br/>recorded replies"| P3
    P1 -->|"I1 validated task"| P2
    P1 -->|"I2 rejection"| P7
    P2 -->|"I3 guardrail stop"| P7
    P2 -->|"I4 approved task,<br/>base commit"| P5
    P5 -->|"I5 screened prompt inputs"| P3
    P5 -->|"I6 secret found<br/>or scan failed"| P7
    P3 -->|"I7 generated tests,<br/>trusted helper"| P4
    P3 -->|"I8 generation outcome,<br/>untestable criteria"| P7
    P4 -->|"I9 test results,<br/>changed-line coverage"| P7
    P5 -->|"I10 Bandit, secret and<br/>card-logging findings"| P7
    P4 -->|"I13 captured test output"| P5
    P5 -->|"I14 unapproved package"| P7
    P4 -.->|"I11 passing baseline"| P6
    P6 -.->|"I12 mutation results"| P7
    P4 -->|"copy of workspace,<br/>tests added"| SBX
    SBX -->|"JUnit XML, coverage data"| P4
    WS -->|"F3 HEAD"| P2
    WS -->|"F3 history, change, manifests,<br/>source outlines, tests"| P5
    WS -->|"F3 whole tree,<br/>change since base"| P4
    P3 -->|"F5 prompt"| LLM
    LLM -->|"F4 reply"| P3
    P7 -->|"F6 reports, patch"| ART
    P1 & P2 & P3 & P4 & P5 & P7 -->|"F7 step lines"| LOG
    P7 -->|"F8 result envelope"| ORCH
```

## Legend

Same notation as Level 0. D5 is internal to the Tester, so it does not appear at Level 0: it is created and deleted inside one call.

## Processes and modules

Paths are relative to `src/tester_agent/`.

| # | Process | What it does | Modules |
| --- | --- | --- | --- |
| 1 | Validate envelope | Parses and validates the task; an invalid task with usable IDs gets a failed result, otherwise the adapter raises. | `adapter.py`, `contract/models.py`, `contract/validation.py` |
| 2 | Check guardrails | Artifact directory outside the workspace (adapter); recorded `PLAN_APPROVAL` for this run; no instructions aimed at the agent in the acceptance criteria (RT-4); target branch not protected; workspace `HEAD` equals `base_commit`; somewhere to write tests (`tests/` ∩ `allowed_paths`); criteria testable (EARS). | `adapter.py`, `guardrails/preflight.py` (`find_injection`), `guardrails/scope.py`, `generation/criteria.py`, `tools/git.py` |
| 5 | Scan for secrets and risks | Before generation: Gitleaks over the history since `base_commit`, a line scan of the exact prompt inputs, then the dependency check (new imports and manifest entries against `approved_dependencies`; RT-3). Before the test run: Bandit on changed Python files (blocking on added lines), a secret scan of added lines, and card fields passed to a log call on added lines (RT-1). After the test run: card numbers in the captured output. Findings are masked. | `security/secret_scan.py`, `security/static_analysis.py`, `security/card_logging.py`, `security/status.py`, `guardrails/dependencies.py`, `pipeline.py` |
| 3 | Generate tests | Builds the versioned prompt, calls the model (Gemini, or a recording), and checks the reply: paths, syntax, imports, no private names, assertions present, every test traced to a criterion. Also rejects a name the file never defines or imports. A rejected reply is retried with feedback up to `max_iterations` times, and only while the budget's repair gate says the next attempt still fits (ADR-0007). Adds the Tester's request helper `tests/tester_http.py` when the repo has none. | `generation/generator.py`, `llm/clients.py`, `prompts/test_generation.v5.md`, `support/tester_http.py`, `budget.py` |
| 4 | Run tests and measure coverage | Copies the workspace into D5, adds the generated tests and helper, runs the whole suite with pytest and pytest-cov without network, re-runs failures to spot flaky tests, keeps what the tests printed and logged, records where each failure came from (the product, or the generated test's own code), and maps coverage to the lines changed since `base_commit`. Each run is cut to the time left in the budget. | `tools/sandbox.py`, `execution/runner.py`, `execution/pytest_attribution.py`, `execution/diffparse.py`, `execution/results.py` |
| 6 | Run mutation tests | **Not built: S3.1 was cut.** Recorded as an optional `mutation` check with status `not_run`. | `quality/mutation.py` (empty) |
| 7 | Decide verdict and report | Turns failures and findings into defects traced to criteria (a failure in the generated test's own code is a test error, which makes the run inconclusive, never a product defect), decides the verdict (ADR-0005), maps it to a status and first error, writes the reports, and after a pass writes `generated_tests.patch` (ADR-0007). | `reporting/report.py`, `reporting/artifacts.py`, `pipeline.py` |
| — | Coordinate and log | Entry points, settings and the JSONL step log. | `pipeline.py`, `adapter.py`, `cli.py`, `config.py`, `step_logger.py` |

## Internal flows

| Flow | Data | Notes |
| --- | --- | --- |
| I1: 1 → 2 | Validated task | |
| I2: 1 → 7 | Rejection | Code and message for an invalid task or artifact directory, before the pipeline. |
| I3: 2 → 7 | Guardrail stop | `approval_missing`, `suspected_prompt_injection`, `protected_branch`, `commit_mismatch`, `no_test_write_scope`, `untestable_criterion`, or `provider_unavailable` when no model is configured. |
| I4: 2 → 5 | Approved task, base commit | The history scan needs `base_commit`; without it the run stops. The dependency check uses `approved_dependencies` from F1's trusted config. |
| I5: 5 → 3 | Screened prompt inputs | Source and helper outlines and existing tests, after the line scan found nothing. |
| I6: 5 → 7 | Secret found or scan failed | `secret_history_detected` or `prompt_source_secret_detected` (blocked), or a scan error (failed). |
| I7: 3 → 4 | Generated tests, trusted helper | Only files that passed every check. |
| I8: 3 → 7 | Generation outcome | Attempts, tokens, untestable criteria with reasons, `test_generation_failed` with the problems found, or `budget_exceeded`. |
| I9: 4 → 7 | Test results, coverage | Each test's outcome, message, reruns and failure origin; changed-line coverage and missed lines. `sandbox_unavailable` when the network cannot be isolated, `budget_exceeded` when time runs out. |
| I10: 5 → 7 | Findings on the change | Bandit, added-line secret, card-logging and captured-output results, as check records and defects. |
| I11, I12 | Mutation | Not built (S3.1 cut). |
| I13: 4 → 5 | Captured test output | What the tests printed and logged, scanned for card numbers (`runtime_log_scan`). |
| I14: 5 → 7 | Unapproved package | `unapproved_dependency` (blocked), or an unreadable change (inconclusive), before the model is called. |

F7 step names, in order: `validation`, `approval`, `criteria_injection`, `branch`/`commit`/`write_scope`/`preflight`, `testability`, `provider`, `secret_history`, `prompt_source_scan`, `dependency_check`, `generation`, `sandbox`/`tests`, `checks`, `generated_tests`, `verdict`. A run logs only the steps it reaches.

## Balance with Level 0

| Flow | Level 0 | Level 1 process(es) |
| --- | --- | --- |
| F1 | Team 4 → Tester | 1 (task), 2 (`repo_path`, trusted config) |
| F2 | D1 → Tester | 2 (settings), 3 (prompt template, recordings) |
| F3 | D2 → Tester | 2 (`HEAD`), 5 (history, change, prompt inputs), 4 (tree, change) |
| F4 | Model → Tester | 3 |
| F5 | Tester → Model | 3 |
| F6 | Tester → D3 | 7 |
| F7 | Tester → D4 | 1, 2, 3, 4, 5, 7 |
| F8 | Tester → Team 4 | 7 |

Every Level 0 flow appears here with the same direction and data, and no new external entity or store crosses the boundary. D5 and the I flows are internal.
