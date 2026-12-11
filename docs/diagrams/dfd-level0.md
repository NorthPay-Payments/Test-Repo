# DFD Level 0: Tester Agent context

**Status:** describes `v1.0.0` (`b360e5e`, 2026-12-11) and the [Tester contract](../../contracts/TESTER_CONTRACT.md). `main` differs from the tag only by #93, which names the criterion of each flaky test in the report; it changes no flow shown here. Solid arrows are implemented. There are no planned flows at this level: every boundary flow is in use. The [Level 1 DFD](dfd-level1.md) decomposes process 0 and balances these flows.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 45, "rankSpacing": 70}}}%%
flowchart TB
    ORCH["Team 4 Orchestrator"]
    LLM["Model provider<br/>(Gemini API)"]
    CFG[["D1 Trusted settings<br/>and recordings"]]
    P0(("0<br/>Verify<br/>Change"))
    WS[["D2 Review workspace"]]
    ART[["D3 Artifacts directory"]]
    LOG[["D4 Step log"]]

    ORCH -->|"F1 task envelope,<br/>repo_path, trusted config"| P0
    CFG -->|"F2 settings, prompt template,<br/>recorded replies"| P0
    WS -->|"F3 HEAD, history, changes since base,<br/>manifests, source and tests"| P0
    P0 -->|"F5 prompt"| LLM
    LLM -->|"F4 reply: test files<br/>and untestable criteria"| P0
    P0 -->|"F6 reports and<br/>generated_tests patch"| ART
    P0 -->|"F7 step lines"| LOG
    P0 -->|"F8 result envelope"| ORCH
```

## Legend

A rectangle is an external entity, the numbered circle is the whole Tester, and a double-sided rectangle is a data store. Arrow labels name data, not actions. Colour has no meaning.

| Box | Meaning |
| --- | --- |
| Team 4 Orchestrator | Calls `adapter.run(task, repo_path, config)` and routes on the returned `status` and first error code (ADR-0005). Owns the human gates, the workspace, commits and merges. |
| Model provider | Gemini (`TESTER_LLM=gemini`, ADR-0003), called over HTTPS. With `mock` or `replay`, recorded replies from D1 are used instead and nothing leaves the machine. |
| 0 Verify Change | The Tester: adapter and pipeline. |
| D1 Trusted settings and recordings | Validated YAML settings and environment overrides, the versioned prompt template, and recorded model replies. Team 4's trusted values (approval, base commit, artifact root, approved dependencies) arrive in F1 instead. |
| D2 Review workspace | Team 4's temporary clone with the Builder's uncommitted change. **The Tester only reads it**: tests run in a separate copy inside process 0. |
| D3 Artifacts directory | Trusted root outside the workspace, supplied by Team 4. Outlives the workspace. |
| D4 Step log | `steps.jsonl` under the artifact root, shown separately from the reports. |

## Boundary flows

| Flow | Direction and data | Notes |
| --- | --- | --- |
| F1 | Team 4 → Tester | Task envelope (criteria, `repo_ref`, constraints, budget) and the separate `repo_path` and trusted config (approval, `base_commit`, `artifacts_dir`, `approved_dependencies`). |
| F2 | D1 → Tester | Provider, model, prompt template, coverage threshold, flaky reruns, sandbox settings; recorded replies for `mock` and `replay`. |
| F3 | D2 → Tester | `HEAD` (compared with `base_commit`), Git history since `base_commit` (Gitleaks), the change since `base_commit` (scope, coverage, Bandit, secrets, card logging, dependency check), requirements files and `pyproject.toml` (dependency check), source and helper outlines and existing tests (prompt), and the whole tree (copied into the sandbox). |
| F4 | Model → Tester | JSON reply: generated test files with the criteria each covers, and criteria the model lists as untestable with a reason. |
| F5 | Tester → Model | The prompt (`test_generation.v5`): criteria, API and helper outlines, existing tests, and feedback from a rejected attempt. Built only after the injection screen, the history and prompt-source secret checks and the dependency check pass. |
| F6 | Tester → D3 | `test_report.json`, `defects.json`, `coverage.json` when coverage was measured, and `generated_tests.patch` after a pass (ADR-0007). |
| F7 | Tester → D4 | JSONL lines with `run_id`, `task_id`, `step` and `outcome`. Adapter rejections before the pipeline write none. |
| F8 | Tester → Team 4 | Contract-valid result: status, errors, summary, `tests_run`, defects, artifacts, metrics (seconds, tokens, iterations). |

## Trust boundaries

- **Untrusted:** the task envelope, everything in the workspace, and the model's reply. Acceptance criteria are screened for instructions aimed at the agent (RT-4, `suspected_prompt_injection`). Criteria and source reach the model as delimited data, and the reply is checked (paths, syntax, imports, names it never defines, assertions, traceability) before anything runs.
- **Before the model is called:** recorded plan approval, the injection screen, protected-branch and base-commit checks, Gitleaks over the branch history, a secret scan of the exact text that would go into the prompt, and the dependency check (RT-3: a package the change adds that is not in `approved_dependencies` gives `unapproved_dependency`; nothing in the change is installed). Any finding stops the run with `blocked_by_guardrail`.
- **When tests run:** only in a temporary copy of the workspace, without network (Linux `unshare`) and with a scrubbed environment. Where the network cannot be isolated, nothing runs (`sandbox_unavailable`). The local development override (`sandbox.allow_unisolated`) runs the tests anyway, but such a run can never return `succeeded`.
- **Card data:** a card field passed to a log call on an added line, or a card number in what the tests printed or logged, is a critical defect (RT-1). Numbers are masked in every report.
- **Budget:** the envelope's token and time limits are enforced (ADR-0007). A run that hits one stops with `failed` / `budget_exceeded` and no verdict.
- **Not built:** mutation testing (S3.1, cut; reported as `not_run`, optional).
