# DFD Level 1: inside the Tester Agent

**Status: S6.2 working draft.** This decomposes process 0 of [Level 0](dfd-level0.md) at `40cd9d1`. Solid arrows show implemented data flows. Dashed arrows show planned transfers. The diagram groups flows by responsibility. Some transfers occur within the same Python function.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 40, "rankSpacing": 80}}}%%
flowchart TB
    ORCH["Team 4 Orchestrator"]
    CFG[["D1 Local trusted settings"]]
    LLM["External model provider"]
    WS[["D2 Review workspace"]]
    ART[["D3 Artifacts directory"]]
    LOG[["D4 Step log"]]

    P1(("1<br/>Validate<br/>envelope"))
    P2(("2<br/>Check<br/>guardrails"))
    P3(("3<br/>Generate<br/>tests"))
    P4(("4<br/>Run tests and<br/>measure coverage"))
    P5(("5<br/>Scan for<br/>security findings"))
    P6(("6<br/>Run mutation<br/>tests"))
    P7(("7<br/>Determine verdict<br/>and report"))

    ORCH -->|"F1 task envelope"| P1
    ORCH -->|"F1 repo_path argument<br/>trusted config argument"| P2
    CFG --->|"F2 local<br/>trusted settings"| P2
    P1 -->|"I1 validated<br/>task"| P2
    P1 -->|"I2 rejection details"| P7
    P2 -->|"I3 artifact-directory or preflight rejection"| P7
    P2 -->|"I4 effective test-write scope and criteria"| P3
    P3 -->|"I5 result status, summary,<br/>errors and attempts"| P7
    P4 -.->|"I6 test and coverage results"| P7
    P4 -.->|"I7 baseline test result"| P6
    P5 -.->|"I8 security findings"| P7
    P6 -.->|"I9 mutation results"| P7
    P2 -.->|"I10 authorized scope<br/>and constraints"| P4
    P2 -.->|"I11 authorized scope<br/>and constraints"| P5
    P2 -.->|"I12 authorized scope<br/>and constraints"| P6
    P3 -->|"I13 verification not run<br/>after successful generation"| P7
    P5 -.->|"I14 pre-model security decision"| P3
    WS -->|"F3 workspace HEAD"| P2
    WS -->|"F3 source and local module inputs"| P3
    WS -.->|"F3 working-tree diff for scope checks"| P2
    WS -.->|"F3 working-tree diff and tests for verification"| P4
    WS -.->|"F3 workspace inputs for security scanning"| P5
    WS -.->|"F3 workspace inputs for mutation testing"| P6
    LLM -.->|"F4 generated test source"| P3
    P3 -.->|"F5 prompt"| LLM
    P3 -.->|"F6 generated test files"| WS
    P7 -.->|"F7 reports and patch"| ART
    P1 -->|"F8 step lines"| LOG
    P2 -->|"F8 step lines"| LOG
    P3 -->|"F8 step lines"| LOG
    P7 -->|"F8 step lines"| LOG
    P7 -->|"F9 result envelope"| ORCH
```

## Legend and boxes

The F1 arrow to process 2 bundles the separate path and config arguments. A rectangle is an external entity; a numbered rounded box is a process; a numbered double-sided rectangle is a data store. As in Level 0, the double-sided rectangle approximates an open-ended data-store rectangle. Solid arrows indicate implemented data flows at the snapshot when the relevant path is reached; dashed arrows indicate planned data flows. Labels describe data, not actions; color has no separate meaning. A solid flow does not imply that every responsibility of its process is implemented.

| Box | Description |
| --- | --- |
| Team 4 Orchestrator | Supplies the three adapter arguments and receives addressable results. |
| D1 Local trusted settings | Validated YAML and selected environment overrides supply provider, prompt template, recording directory, artifact root and check settings. Standalone approval records come from the configured file. Team 4’s workspace path and trusted config arrive separately via F1. |
| External model provider | Planned external prompt and reply exchanges. The pipeline reads local recordings for both `mock` and `replay`. |
| D2 Review workspace | Temporary workspace given by `repo_path`, described by the contract as a clone with an uncommitted Builder patch. |
| D3 Artifacts directory | Trusted output root intended for persistent reports and patch artifacts. |
| D4 Step log | JSONL log, logically separate here but physically under the configured artifacts root. |
| 1 Validate envelope | Validate task data and identify addressable rejections. |
| 2 Check guardrails | Validate a supplied artifact directory at the adapter. In the pipeline, check recorded approval, target branch, workspace HEAD when configured, and effective test-write scope. Working-tree change-scope verification is planned. |
| 3 Generate tests | Check criterion testability and generate validated candidates in memory from local recordings. |
| 4 Run tests and measure coverage | Planned test execution and changed-line coverage. |
| 5 Scan for security findings | Standalone secret and Bandit scanners exist. Pre-model protection and findings transfer to reporting remain planned. |
| 6 Run mutation tests | Planned test-quality analysis. |
| 7 Determine verdict and report | The adapter and pipeline construct validated envelopes. Check-derived verdicts and reports await integration of the standalone rules. |

## Internal flows and logging

| Flow | Data | Status at `40cd9d1` |
| --- | --- | --- |
| I1: 1 → 2 | Validated task | `adapter.run` passes the parsed task to `TesterAgent.run` after the supplied artifact-directory check. `TesterAgent.run` parses the task before pipeline preflight. Both the adapter’s artifact-directory validation and pipeline preflight use the validated task context. |
| I2: 1 → 7 | Task rejection details | When both correlation identifiers are usable, the adapter passes them and the rejection code and message to `_failed`. Otherwise it raises for Team 4 to handle. |
| I3: 2 → 7 | Artifact-directory or preflight rejection | For an invalid supplied directory, the adapter calls `_failed` with the parsed IDs, `artifacts_dir_invalid` and the reason before loading settings or entering the pipeline. Pipeline approval, target branch, commit and write-scope failures call `_result` with the corresponding status, code and reason. |
| I4: 2 → 3 | Effective test-write scope and criteria | Generation follows successful preflight. `TesterAgent.run` reads acceptance criteria from the validated task and recomputes effective write roots from the task’s allowed paths for `generate_tests`. The call also uses the workspace path, trusted approved dependencies and the task’s iteration limit. |
| I5: 3 → 7 | Result status, summary, errors and attempts | The pipeline calls `_result` directly with the selected status, summary, error details and, when generation was attempted, the iteration count. The success summary includes candidate test and file counts, criterion IDs and prompt version. The failure path passes up to ten `test_generation_failed` errors. Untestable criteria, unavailable providers and missing recordings each have an early result. Candidate files and the test-to-criterion map stay in memory. |
| I6: 4 → 7 | Test and coverage results | Planned. |
| I7: 4 → 6 | Baseline test result | Planned. |
| I8: 5 → 7 | Security findings | Planned. The standalone scanners return masked or sanitized findings. Converting these into verdict and contract evidence remains pending. |
| I9: 6 → 7 | Mutation results | Planned. |
| I10–I12: 2 → 4, 5, 6 | Authorized scope and relevant constraints | Planned; convey the applicable workspace and change scope to execution, security and mutation analysis. |
| I13: 3 → 7 | Verification not run after successful generation | The pipeline logs `checks / not_run` and selects `needs_clarification / inconclusive` when generation succeeds. This is the reason conveyed in the I5 result inputs. No separate check record is passed to `_result`. |
| I14: 5 → 3 | Pre-model security decision | Proposed pre-model security interface, pending integration agreement; its representation and enforcement remain undecided. Its goal is to prevent sensitive source content reaching a model. |

Both `mock` and `replay` use `ReplayLLM` with a local ticket-and-task recording or a ticket-level fallback. Prompt construction and reply handling stay inside process 3. The pipeline does not call an external provider. Generated candidates remain in memory, so successful generation produces zero tests run and no defect or artifact entries.

F8 represents JSONL lines with `run_id`, `task_id`, `step` and `outcome`. Process 1 accounts for pipeline validation, process 2 for approval and preflight, process 3 for testability and provider failures and generation outcomes, and process 7 for the pipeline’s final `checks / not_run` event after successful generation. The logger is shared, and process 7’s arrow represents the pipeline event alongside result construction. Task and artifact-directory rejections in the adapter happen before pipeline logging. Current envelopes carry no log URI.

In the intended flow, process 3 writes generated tests to D2 via F6 inside both `tests/` and `constraints.allowed_paths`. Process 4 retrieves generated and existing tests with other verification inputs via dashed F3. The solid F3 source and local module inputs to process 3 support generation and import checks.

Process 5’s planned pre-model decision reaches process 3 through I14. Security findings would reach process 7 through I8. The interface, enforcement and result mapping for pre-model protection remain open.

## Processes and modules

Paths below are relative to `src/tester_agent/`; empty files are placeholders, not implemented modules.

| # | Process | Module paths and implementation status at `40cd9d1` |
| --- | --- | --- |
| 1 | Validate envelope | `contract/validation.py`, `contract/models.py`, `adapter.py`, `pipeline.py` validate inputs and results and handle addressable task rejections. |
| 2 | Check guardrails | `guardrails/preflight.py`, `guardrails/scope.py`, `tools/git.py` and `adapter.py` implement the current approval, target branch, optional HEAD comparison, effective test-write scope and supplied artifact-directory checks. The generated-test patch scope helper is standalone. |
| 3 | Generate tests | `generation/criteria.py`, `generation/generator.py` and `llm/clients.py` support criterion testability and replay-backed generation with path, source and traceability checks. |
| 4 | Run tests and measure coverage | `execution/runner.py`, `execution/diffparse.py` and `tools/sandbox.py` are empty placeholders. |
| 5 | Scan for security findings | `security/secret_scan.py`, `security/static_analysis.py` and `security/status.py` provide standalone interfaces and statuses. Pipeline integration is pending. |
| 6 | Run mutation tests | `quality/mutation.py`: empty placeholder. |
| 7 | Determine verdict and report | `reporting/report.py` implements standalone verdict and mapping rules. `pipeline.py` and `adapter.py` construct and validate current envelopes. Check aggregation and reports remain planned. |
| — | Coordinate and log | `pipeline.py`, `adapter.py`, `cli.py`, `config.py` and `step_logger.py` provide entry points, settings, current pipeline coordination and JSONL logging. Budget enforcement across checks remains pending. |

## External-flow balance with Level 0

F3 has implemented and planned portions. Repeated F3 and F8 arrows identify consumers or producers of the same boundary flow.

| Flow | External entity or store; direction and data | Level 1 process(es) | Status |
| --- | --- | --- | --- |
| F1 | Team 4 → Tester: task envelope | 1 | Implemented |
| F1 | Team 4 → Tester: `repo_path` argument | 2 | Implemented adapter input |
| F1 | Team 4 → Tester: trusted config argument | 2 | Implemented adapter input |
| F2 | D1 → Tester: local trusted settings | 2 | Implemented |
| F3 | D2 → Tester: workspace HEAD and source inputs | 2 for HEAD, 3 for source and local module inputs | Implemented on the relevant paths |
| F3 | D2 → Tester: working-tree diff and tests for verification | 2 for scope, 4 for execution and coverage, 5 for security, 6 for mutation inputs | Planned |
| F4 | External model provider → Tester: generated test source | 3 | Planned |
| F5 | Tester → external model provider: prompt | 3 | Planned |
| F6 | Tester → D2: generated test files | 3 | Planned |
| F7 | Tester → D3: reports and patch | 7 | Planned |
| F8 | Tester → D4: step lines | 1, 2, 3, 7 | Implemented for the pipeline events described above |
| F9 | Tester → Team 4: result envelope | 7 | Implemented for addressable results |

The two levels match in boundary entities, stores, directions and implementation status for F1–F9.

## Open architectural issues

Pre-model security enforcement and result mapping still need agreement before enabling external providers. The Gitleaks interface can snapshot uncommitted changes in an isolated clone. Verify history and tool availability and patch coverage in Team 4’s workspace when wiring it in. Bandit can flag Medium and High findings on verified added lines while retaining the severity of unchanged-line findings. The standalone verdict rules block Medium or higher defects, and the frozen contract bars High defects in a `succeeded` result. The mapping of unchanged-line High findings into verdict and contract defects remains open. A required check that did not run cannot count as passed under ADR-0005. Check aggregation, reports and the `generated_tests` patch remain planned under ADR-0007.
