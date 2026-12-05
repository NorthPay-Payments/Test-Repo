# DFD Level 0: Tester Agent context

**Status: draft (S6.1, Sprint 1).** Shows the design agreed in [the contract](../../contracts/TESTER_CONTRACT.md) and ADRs 0003–0007. Most modules are not built yet; S6.2 checks this against the code in Week 9.

The whole Tester is one process (0). Everything outside it is an external entity (rectangle) or a data store (cylinder). Each arrow is labelled with its flow number and data; the table below lists what each flow contains.

```mermaid
flowchart TB
    ORCH["Team 4 Orchestrator"]
    CFG[("Trusted config")]
    LLM["Model provider"]
    P0(("0<br/>Tester Agent"))
    WS[("Review workspace")]
    ART[("Artifacts store")]
    LOG[("Step log")]

    ORCH -->|"F1 task envelope"| P0
    P0 -->|"F9 result envelope"| ORCH
    CFG -->|"F2 trusted settings"| P0
    P0 -->|"F5 prompt"| LLM
    LLM -->|"F4 generated test source"| P0
    WS -->|"F3 source and diff"| P0
    P0 -->|"F6 generated test files"| WS
    P0 -->|"F7 reports and patch"| ART
    P0 -->|"F8 step lines"| LOG
```

## Inputs and outputs (the balance rule for Level 1)

| Flow | Direction | Data | From / to | Contents |
| --- | --- | --- | --- | --- |
| F1 | In | Task envelope | Team 4 Orchestrator | criteria, `repo_ref`, constraints, budget |
| F2 | In | Trusted settings | Team 4's `make_config()`, or `config/tester.config.yaml` standalone | approval, `base_commit`, check commands, approved dependencies, `artifacts_dir`, Tester check settings |
| F3 | In | Source and diff | Review workspace (clone of `main` + Builder patch, not committed) | source files, diff against base, `HEAD` commit |
| F4 | In | Generated test source | Model provider (Gemini, Ollama, mock or replay) | test code, token counts |
| F5 | Out | Prompt | Model provider | acceptance criteria as delimited data, the API shape (not implementation bodies) |
| F6 | Out | Generated test files | Review workspace | new files under `tests/` only; Team 4 deletes the workspace after the call |
| F7 | Out | Reports and patch | Artifacts store (`artifacts_dir/run_id/task_id/`) | report files, `generated_tests` patch |
| F8 | Out | Step lines | Step log (JSONL) | one line per step: `run_id`, `task_id`, step, outcome |
| F9 | Out | Result envelope | Team 4 Orchestrator | status, `tests_run`, defects, summary, artifact uris, metrics, errors |

[Level 1](dfd-level1.md) must show exactly these flows at its edge.

## Trust boundaries

- **Untrusted:** the task envelope (ticket text is data, never instructions), the Builder's code in the workspace, and the model's output. All three are validated before use.
- **Trusted:** the config. Approval, commit id, check commands and dependency list never come from the envelope.
- **Never crosses out:** secrets and full card numbers. They are masked before reaching the result, artifacts, logs or a prompt (S4.1).
- **The Tester never commits, merges or pushes.** Team 4 applies the `generated_tests` patch after a `succeeded` result (ADR-0007).
