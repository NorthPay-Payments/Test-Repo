# DFD Level 0: Tester Agent context

**Status: S6.2 working draft.** Reviewed against local `main` commit `40cd9d1` and the [frozen contract](../../contracts/TESTER_CONTRACT.md). The pipeline validates inputs, runs preflight and checks criterion testability before replay-backed test generation. Secret scanning, Bandit and verdict rules exist as standalone components. Both DFDs now describe `40cd9d1` and distinguish implemented flows from planned flows.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 45, "rankSpacing": 70}}}%%
flowchart TB
    ORCH["Team 4 Orchestrator"]
    CFG[["D1 Local trusted settings"]]
    LLM["External model provider"]
    P0(("0<br/>Verify Change"))
    WS[["D2 Review workspace"]]
    ART[["D3 Artifacts directory"]]
    LOG[["D4 Step log"]]

    ORCH -->|"F1 task envelope<br/>repo_path argument<br/>trusted config argument"| P0
    CFG --->|"F2 local<br/>trusted settings"| P0
    WS -->|"F3 workspace HEAD and source inputs"| P0
    WS -.->|"F3 working-tree diff and tests for verification"| P0
    LLM -.->|"F4 generated test source"| P0
    P0 -.->|"F5 prompt"| LLM
    P0 -.->|"F6 generated test files"| WS
    P0 -.->|"F7 reports and patch"| ART
    P0 -->|"F8 step lines"| LOG
    P0 ---->|"F9 result<br/>envelope"| ORCH
```

F1 represents three separate call arguments on one arrow. Both F3 arrows represent the same workspace-to-Tester boundary flow. They show which workspace inputs the pipeline consumes today and which are still planned.

## Legend and boxes

- **Rectangle** represents an external entity. **Numbered rounded process** represents the entire Tester. **Numbered double-sided rectangle** approximates an open-ended data store in Mermaid.
- **Solid arrows** show implemented data transfers when the relevant path is reached. **Dashed arrows** show planned transfers. Arrow labels identify the data, and color carries no status.

| Box | Meaning |
| --- | --- |
| Team 4 Orchestrator | Calls the Tester adapter and receives an addressable result. It supplies `task`, `repo_path`, and trusted `config` as separate arguments. |
| 0 Verify Change | The Tester adapter and pipeline. The current path reaches in-memory replay-backed generation. Execution, scanner integration and verdict aggregation remain pending. |
| External model provider | Intended source of generated tests. Provider exchanges are planned. |
| D1 Local trusted settings | Validated YAML settings and selected environment overrides. Standalone execution also reads approval records from its configured file. Team 4's trusted config arrives separately via F1. |
| D2 Review workspace | Temporary workspace identified by `repo_path`. Under the contract it contains the uncommitted Builder patch and Team 4 owns its lifecycle. |
| D3 Artifacts directory | Trusted output root that can outlive the workspace. Reports and a generated-tests patch are planned here. |
| D4 Step log | The JSONL step log lives under the configured artifact root and is shown separately from planned report and patch outputs. |

## External flows and implementation status

| Flow | Direction and data | Status at `40cd9d1` |
| --- | --- | --- |
| F1 | Team 4 → Tester: task envelope, separate `repo_path`, separate trusted `config` | Implemented. The envelope carries criteria, `repo_ref`, constraints and budget. The adapter uses the supplied workspace path, approval, `base_commit`, optional `artifacts_dir` and `approved_dependencies`. Approved dependencies feed generated-code import checks. `check_commands` is reserved for execution integration. |
| F2 | Local trusted settings → Tester: YAML settings and environment overrides, plus standalone approval records where applicable | Implemented. Settings are loaded from `TESTER_CONFIG`, the checkout or packaged defaults unless an explicit config file is selected. They include the prompt template, recording directory, artifact root and check settings. The adapter applies relevant Team 4 overrides. Standalone execution reads its configured approvals file. |
| F3 | Review workspace → Tester: workspace HEAD and source inputs, plus planned working-tree diff and tests for verification | Partially implemented. Preflight reads workspace `HEAD` when a trusted base commit is configured. Generation reads top-level Python source for API shapes and inspects local modules for import checks. Working-tree diff extraction and retrieval of tests for execution remain planned. |
| F4 | External model provider → Tester: generated test source | Planned. The implemented generation path replays local recorded replies. |
| F5 | Tester → external model provider: prompt | Planned. The current pipeline constructs a versioned prompt for local replay. |
| F6 | Tester → review workspace: generated test files | Planned. The pipeline validates candidate paths, source and criterion traceability in memory. Future writes must fall under both `tests/` and the task's allowed paths. |
| F7 | Tester → artifacts directory: reports and `generated_tests` patch | Planned. Results currently carry an empty artifact list. [ADR-0007](../adr/0007-artifacts-generated-tests-and-budget.md) describes the intended handoff. |
| F8 | Tester → step log: JSONL step lines | Implemented when the pipeline is reached. Lines carry `run_id`, `task_id`, `step` and `outcome` under `<artifacts root>/<run_id>/<task_id>/steps.jsonl`. Events cover validation, approval, preflight, testability and provider failure paths, and generation outcomes. Successful generation logs `checks / not_run`. Pre-pipeline adapter rejections produce no step lines. The result carries no log URI. |
| F9 | Tester → Team 4: result envelope | Implemented for addressable results. The pipeline returns guardrail or other failure results, clarification for untestable criteria, and `needs_clarification / inconclusive` when a recording is missing or generation succeeds without verification. Current results contain zero tests run and no defects or artifacts. The adapter can return addressable task or artifact-directory rejections before the pipeline. Team 4 handles exceptions, timeouts and invalid results under the contract. |

Both `mock` and `replay` select `ReplayLLM` in the pipeline. The replay client uses a local ticket-and-task recording or a ticket-level fallback. Gemini and Ollama return `failed / provider_unavailable`. Replay stays within the Tester boundary, so F4 and F5 remain dashed. Generated candidates stay in memory. The pipeline runs no tests, coverage checks, mutation checks or security scanners, and does not call the standalone verdict rules.

The standalone CLI accepts a task and local trusted settings, and reads approvals from the configured file. F1 depicts the Team 4 adapter call.

## Trust and intended safeguards

The task envelope, workspace contents and generated output are untrusted. The pipeline validates the envelope and requires matching plan approval before checking the target branch, workspace HEAD when configured, test-write scope and criterion testability. It checks candidate paths and generated code before accepting the in-memory candidates. Pre-model protection and its result mapping must still be agreed and integrated before enabling external calls.

- **Secret scanning.** Standalone line and Gitleaks interfaces return masked or redacted findings. Gitleaks can snapshot uncommitted changes in an isolated clone. Pipeline wiring and verification of history, tool availability and patch coverage in Team 4's workspace remain open.
- **Bandit.** The standalone interface scans selected Python files and can flag Medium and High findings on supplied added lines as blocking. The pipeline still needs a verified added-line map and a decision on how unchanged-line High findings feed verdict and contract defects while preserving severity. The contract bars High defects in a `succeeded` result.
- **Verdict and artifacts.** The standalone verdict rules take check records and defects as inputs. The pipeline still needs to collect and translate that evidence, invoke the rules and produce reports and the generated-tests patch. A required check that did not run cannot count as passed. Team 4 owns commits, pushes and merges.

The [Level 1 DFD](dfd-level1.md) decomposes the same F1–F9 boundaries and records their implemented and planned portions in its balance table.
