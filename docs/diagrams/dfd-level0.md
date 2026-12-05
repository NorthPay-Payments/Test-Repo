# DFD Level 0: Tester Agent context

**Status: draft (S6.1, Sprint 1).** Shows the design agreed in [the contract](../../contracts/TESTER_CONTRACT.md) and ADRs 0003–0007. Most modules are not built yet; S6.2 checks this against the code in Week 9.

The whole Tester is one process (0). Everything outside it is an external entity (rectangle) or a data store (cylinder). Every arrow carries the data named on it.

```mermaid
flowchart LR
    ORCH["Team 4 Orchestrator<br/>(manager)"]
    CFG[("Trusted config<br/>Team 4 make_config()<br/>or config/tester.config.yaml")]
    WS[("Review workspace<br/>clone of main + Builder patch,<br/>not committed")]
    LLM["Model provider<br/>Gemini / Ollama / mock / replay"]
    ART[("Artifacts store<br/>artifacts_dir/run_id/task_id/")]
    LOG[("Step log<br/>JSONL")]

    P0(("0<br/>Tester Agent"))

    ORCH -->|"task envelope<br/>(criteria, repo_ref, constraints, budget)"| P0
    CFG -->|"approval, base_commit, check commands,<br/>approved dependencies, artifacts_dir,<br/>Tester check settings"| P0
    WS -->|"source files, diff vs base, HEAD commit"| P0
    P0 -->|"generated test files (tests/ only)"| WS
    P0 -->|"prompt: criteria as delimited data + API shape"| LLM
    LLM -->|"generated test source, token counts"| P0
    P0 -->|"report files + generated_tests patch"| ART
    P0 -->|"one line per step (run_id, task_id, step, outcome)"| LOG
    P0 -->|"result envelope<br/>(status, tests_run, defects, summary,<br/>artifact uris, metrics, errors)"| ORCH
```

## Inputs and outputs (the balance rule for Level 1)

| Direction | Data flow | From / to |
| --- | --- | --- |
| In | Task envelope | Team 4 Orchestrator |
| In | Trusted config | Team 4's `make_config()`, or the config file when run standalone |
| In | Source files, diff, HEAD commit | Review workspace |
| In | Generated test source, token counts | Model provider |
| Out | Result envelope | Team 4 Orchestrator |
| Out | Generated test files | Review workspace (`tests/` only; Team 4 deletes the workspace after the call) |
| Out | Prompt | Model provider |
| Out | Report files and `generated_tests` patch | Artifacts store |
| Out | Step log lines | Step log |

[Level 1](dfd-level1.md) must show exactly these flows at its edge.

## Trust boundaries

- **Untrusted:** the task envelope (ticket text is data, never instructions), the Builder's code in the workspace, and the model's output. All three are validated before use.
- **Trusted:** the config. Approval, commit id, check commands and dependency list never come from the envelope.
- **Never crosses out:** secrets and full card numbers. They are masked before reaching the result, artifacts, logs or a prompt (S4.1).
- **The Tester never commits, merges or pushes.** Team 4 applies the `generated_tests` patch after a `succeeded` result (ADR-0007).
