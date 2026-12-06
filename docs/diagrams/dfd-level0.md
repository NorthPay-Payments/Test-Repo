# DFD Level 0: Tester Agent context

**Status: S6.2 working draft.** Reviewed against local `main` commit `4424251` and the [frozen contract](../../contracts/TESTER_CONTRACT.md). Solid flows describe behavior present at that snapshot; dashed flows describe intended behavior that is not yet integrated. S1.1, S4.1 and S4.2 are separate, unmerged PR work and are not represented as completed implementation here. This diagram must be revisited as the implementation changes.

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
    WS -.->|"F3 source and diff"| P0
    LLM -.->|"F4 generated test source"| P0
    P0 -.->|"F5 prompt"| LLM
    P0 -.->|"F6 generated test files"| WS
    P0 -.->|"F7 reports and patch"| ART
    P0 -->|"F8 step lines"| LOG
    P0 ---->|"F9 result<br/>envelope"| ORCH
```

The F1 arrow bundles three separate call arguments to avoid overlapping labels.

## Legend and boxes

- **Rectangle:** external entity; **numbered rounded process:** the entire Tester; **numbered double-sided rectangle:** data store. Mermaid's double-sided rectangle is the closest practical approximation used here for an open-ended data-store rectangle; it is not a claim that the sides are literally open.
- **Solid arrow:** an implemented flow at the reviewed snapshot, when the relevant path is reached. **Dashed arrow:** a planned external flow, not yet integrated. Arrow labels name the data. No color has a separate meaning.

| Box | Meaning |
| --- | --- |
| Team 4 Orchestrator | Calls the Tester adapter and receives an addressable result. It supplies `task`, `repo_path`, and trusted `config` as separate arguments. |
| 0 Verify Change | The whole Tester, including its adapter and pipeline; its current implementation is a walking skeleton. |
| External model provider | Intended external provider for generated tests. The current pipeline does not call one. |
| D1 Local trusted settings | The Tester's YAML configuration and environment overrides; standalone execution also reads approval records from its configured approvals file. Team 4's separate config argument arrives via F1. |
| D2 Review workspace | The temporary workspace identified by `repo_path`; the contract describes a clone with the Builder patch applied but not committed. Team 4 owns its lifecycle. |
| D3 Artifacts directory | Trusted output root that can outlive the workspace. Reports and a generated-tests patch are planned here. |
| D4 Step log | `steps.jsonl`, logically shown separately to identify the logging flow; physically it is under the configured artifacts root, not necessarily a separate directory or store. |

## External flows and implementation status

| Flow | Direction and data | Status at `4424251` |
| --- | --- | --- |
| F1 | Team 4 → Tester: task envelope; separate `repo_path`; separate trusted `config` | Implemented adapter interface. The envelope contains criteria, `repo_ref`, constraints and budget. `repo_path` is not inside the envelope. The config can provide the plan-approval record, `base_commit` and `artifacts_dir`; check commands and approved dependencies are for later work. |
| F2 | Local trusted settings → Tester: YAML settings and environment overrides; standalone approval records | Implemented. The adapter loads the Tester's own settings and applies Team 4's relevant overrides; standalone execution reads its configured approvals file. The plan approval comes from trusted configuration, never the task envelope. |
| F3 | Review workspace → Tester: source and diff | Planned. The current adapter stores the workspace path and base commit but the pipeline does not read source, calculate a diff or verify `HEAD`. |
| F4 | External model provider → Tester: generated test source | Planned. The current pipeline receives no generated test source from an external provider. |
| F5 | Tester → external model provider: prompt | Planned. The current pipeline does not send criteria or source to an external model. |
| F6 | Tester → review workspace: generated test files | Planned. Generated test writes must be under both `tests/` and the allowed paths in the task constraints. |
| F7 | Tester → artifacts directory: reports and `generated_tests` patch | Planned. The walking skeleton does not create these artifacts or return their URIs. The intended patch handoff is described in [ADR-0007](../adr/0007-artifacts-generated-tests-and-budget.md). |
| F8 | Tester → step log: JSONL step lines | Implemented when the pipeline is reached. It writes `run_id`, `task_id`, `step` and `outcome` under `<artifacts root>/<run_id>/<task_id>/steps.jsonl`: validation and approval, and `checks: not_run` on the approved mock path. Adapter rejections before pipeline entry do not produce these pipeline log lines. The current result does not include a log artifact URI. |
| F9 | Tester → Team 4: result envelope | Implemented for addressable adapter results. Missing approval returns `blocked_by_guardrail` / `approval_missing`; the approved mock path returns `needs_clarification` / `inconclusive` with zero tests run. Invalid tasks with usable identifiers and invalid supplied artifact directories can return a failure before the pipeline; without usable identifiers the adapter raises. Under the contract, Team 4 handles exceptions, timeouts and invalid results. |

In the approved mock path, the pipeline calls the in-process `MockLLM` with a fixed probe string and ignores its default empty response. This is an internal check of the provider interface, not F4/F5, a real model interaction, test generation or test execution. Non-mock providers are not implemented in this pipeline.

The diagram focuses on Team 4's adapter boundary. The standalone CLI also accepts a task and local trusted settings, and reads approval records from the configured file; it does not use the Team 4 call shown as F1.

## Trust and intended safeguards

The task envelope, workspace contents and eventual model output are untrusted. The current pipeline validates the envelope and checks the trusted plan approval; it does not yet validate workspace contents or generated output. Secret scanning, masking, generated-code safety and other planned checks must not be assumed operational from this diagram. A required check that has not run must not be represented as passed. The Tester does not commit, merge or push; the generated-tests patch handoff is an intended integration described in ADR-0007.

The [Level 1 DFD](dfd-level1.md) uses the same external boundaries, stores and flow statuses; its balance table records the corresponding internal processes.
