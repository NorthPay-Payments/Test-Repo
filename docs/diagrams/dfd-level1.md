# DFD Level 1: inside the Tester Agent

**Status: S6.2 working draft.** This decomposes process 0 of [Level 0](dfd-level0.md), reviewed against implementation snapshot `4424251`. S1.1, S4.1 and S4.2 are separate, unmerged PR work. The diagram combines implemented and planned data flows; it is not an execution sequence. The sequence diagram will address execution order.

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
    P2 -->|"I3 approval block reason"| P7
    P2 -.->|"I4 authorized scope and criteria"| P3
    P3 -.->|"I5 test map"| P7
    P4 -.->|"I6 test and coverage results"| P7
    P4 -.->|"I7 baseline test result"| P6
    P5 -.->|"I8 security findings"| P7
    P6 -.->|"I9 mutation results"| P7
    P2 -.->|"I10 authorized scope<br/>and constraints"| P4
    P2 -.->|"I11 authorized scope<br/>and constraints"| P5
    P2 -.->|"I12 authorized scope<br/>and constraints"| P6
    P2 -->|"I13 checks not run"| P7
    P5 -.->|"I14 pre-model security decision"| P3
    WS -.->|"F3 source and diff"| P2
    WS -.->|"F3 source and diff"| P4
    WS -.->|"F3 source and diff"| P5
    WS -.->|"F3 source and diff"| P6
    LLM -.->|"F4 generated test source"| P3
    P3 -.->|"F5 prompt"| LLM
    P3 -.->|"F6 generated test files"| WS
    P7 -.->|"F7 reports and patch"| ART
    P1 -->|"F8 step lines"| LOG
    P2 -->|"F8 step lines"| LOG
    P7 -->|"F8 step lines"| LOG
    P7 -->|"F9 result envelope"| ORCH
```

## Legend and boxes

The F1 arrow to process 2 bundles the separate path and config arguments. A rectangle is an external entity; a numbered rounded box is a process; a numbered double-sided rectangle is a data store. As in Level 0, the double-sided rectangle approximates an open-ended data-store rectangle. Solid arrows indicate implemented data flows at the snapshot when the relevant path is reached; dashed arrows indicate planned data flows. Labels describe data, not actions; color has no separate meaning. A solid flow does not imply that every responsibility of its process is implemented.

| Box | Description |
| --- | --- |
| Team 4 Orchestrator | Supplies the three adapter arguments and receives addressable results. |
| D1 Local trusted settings | Tester's YAML settings and environment overrides; standalone approval records also come from the configured file. Team 4's config argument is F1. |
| External model provider | Planned external source of generated test text. The current mock is internal. |
| D2 Review workspace | Temporary workspace given by `repo_path`, described by the contract as a clone with an uncommitted Builder patch. |
| D3 Artifacts directory | Trusted output root intended for persistent reports and patch artifacts. |
| D4 Step log | JSONL log, logically separate here but physically under the configured artifacts root. |
| 1 Validate envelope | Validate task data and identify addressable rejections. |
| 2 Check guardrails | Check plan approval now; intended to establish repository and authorized scope constraints. |
| 3 Generate tests | Planned generation and safe handling of generated tests. |
| 4 Run tests and measure coverage | Planned test execution and changed-line coverage. |
| 5 Scan for security findings | Planned security scan responsibilities, including pre-model protection and findings for reporting. |
| 6 Run mutation tests | Planned test-quality analysis. |
| 7 Determine verdict and report | Currently represents skeleton result construction as well as planned verdict aggregation and reports. |

## Internal flows and logging

| Flow | Data | Status at `4424251` |
| --- | --- | --- |
| I1: 1 → 2 | Validated task | Implemented; the adapter and pipeline validate task data. |
| I2: 1 → 7 | Rejection details | Implemented for adapter rejections with usable run and task identifiers. Without them the adapter raises; Team 4 handles the exception under the contract. |
| I3: 2 → 7 | Approval block reason | Implemented for missing plan approval. Other guardrail failures remain planned. |
| I4: 2 → 3 | Authorized scope and criteria | Planned; scope is not yet established and the current mock probe receives neither scope nor criteria. |
| I5: 3 → 7 | Test map | Planned; no test-to-criterion map or generation metrics are produced. |
| I6: 4 → 7 | Test and coverage results | Planned. |
| I7: 4 → 6 | Baseline test result | Planned. |
| I8: 5 → 7 | Security findings | Planned; no integrated scan or masking is claimed. |
| I9: 6 → 7 | Mutation results | Planned. |
| I10–I12: 2 → 4, 5, 6 | Authorized scope and relevant constraints | Planned; convey the applicable workspace and change scope to execution, security and mutation analysis. |
| I13: 2 → 7 | Checks not run | Implemented in substance: after approval and the internal mock probe, the pipeline constructs an inconclusive result indicating verification checks were not run. This is a logical data flow within `pipeline.py`, not a claim that process 2 implements generation or that process 7 has a verdict engine. |
| I14: 5 → 3 | Pre-model security decision | Proposed pre-model security interface, pending integration agreement; its representation and enforcement remain undecided. Its goal is to prevent sensitive source content reaching a model. |

The `MockLLM` probe is an internal call from the pipeline after approval, with a fixed string and an ignored default empty response. It is not F4/F5 and does not generate or execute tests. A missing approval returns `blocked_by_guardrail` / `approval_missing`; the approved mock path returns `needs_clarification` / `inconclusive`, with zero tests run. Addressable adapter failures may return before the pipeline. Exceptions, timeouts and invalid results are handled by Team 4 as described in the contract.

F8 represents `StepLogger` writing validation, approval, and, on the approved mock path, `checks: not_run` JSONL entries. The arrows from processes 1, 2 and 7 group these current log events by responsibility; process 7's F8 represents the pipeline's checks-not-run event, not an implemented reporting module. Adapter rejection before pipeline entry produces no pipeline step lines. The current result contains no log artifact URI. The diagram does not claim that all seven processes currently log.

The planned generated tests reach process 4 through D2: process 3 writes generated test files to the review workspace via F6. Process 4 retrieves those same files from D2 through its F3 workspace read, alongside existing tests, source and diff; F3's short label `source and diff` includes those test files. Both the write and retrieval are planned. The intended write scope is the intersection of `tests/` and `constraints.allowed_paths`.

Process 5's planned pre-model safeguards must prevent sensitive source content reaching an external model; its planned findings may also feed reporting through I8. This distinction does not prescribe a complete order for security checks, generation and execution. The current pipeline implements neither safeguard. Detailed order and the interface between pre-model protection and generation remain to be designed and shown in the sequence diagram.

## Processes and modules

Paths below are relative to `src/tester_agent/`; empty files are placeholders, not implemented modules.

| # | Process | Module paths and implementation status at `4424251` |
| --- | --- | --- |
| 1 | Validate envelope | `contract/validation.py`, `contract/models.py`, `adapter.py`: implemented validation and addressable rejection handling. |
| 2 | Check guardrails | `guardrails/preflight.py`: implemented approval check; `adapter.py`: supplied artifacts-directory validation; `guardrails/scope.py`: empty, scope and other checks planned. |
| 3 | Generate tests | `generation/criteria.py`, `generation/generator.py`: empty; `llm/clients.py`: interface and mock only. S1.1 is unmerged PR work. |
| 4 | Run tests and measure coverage | `execution/runner.py`, `execution/diffparse.py`, `tools/sandbox.py`, `tools/git.py`: empty placeholders. |
| 5 | Scan for security findings | `security/secret_scan.py`, `security/static_analysis.py`: empty; S4.1 and S4.2 are unmerged PR work. |
| 6 | Run mutation tests | `quality/mutation.py`: empty placeholder. |
| 7 | Determine verdict and report | `reporting/report.py`: empty; `pipeline.py` and `adapter.py` construct and validate skeleton results. Full verdict aggregation and reporting are planned. |
| — | Coordinate and log | `pipeline.py`, `adapter.py`, `cli.py`, `config.py`, `step_logger.py`: implemented skeleton entry, settings, approval coordination and logging; full pipeline and budget handling are planned. |

## External-flow balance with Level 0

The status applies to the boundary flow, not every downstream consumer. Multiple arrows carrying F3 or F8 represent the same boundary data at several internal processes.

| Flow | External entity or store; direction and data | Level 1 process(es) | Status |
| --- | --- | --- | --- |
| F1 | Team 4 → Tester: task envelope | 1 | Implemented |
| F1 | Team 4 → Tester: `repo_path` argument | 2 | Implemented adapter input |
| F1 | Team 4 → Tester: trusted config argument | 2 | Implemented adapter input |
| F2 | D1 → Tester: local trusted settings | 2 | Implemented |
| F3 | D2 → Tester: source and diff | 2, 4, 5, 6 | Planned |
| F4 | External model provider → Tester: generated test source | 3 | Planned |
| F5 | Tester → external model provider: prompt | 3 | Planned |
| F6 | Tester → D2: generated test files | 3 | Planned |
| F7 | Tester → D3: reports and patch | 7 | Planned |
| F8 | Tester → D4: step lines | 1, 2, 7 | Implemented for the current logged events |
| F9 | Tester → Team 4: result envelope | 7 | Implemented for addressable results |

These boundary entities, stores, directions, data labels and statuses match the revised Level 0.

## Open architectural issues

The exact integration of pre-model security checks, verified diffs and guardrail scope with generation remains planned. The frozen contract's restriction on `succeeded` results carrying High defects and the separate classification of unchanged-line High Bandit findings remain an unresolved integration issue; this diagram does not change severity or settle the contract. A required check that has not run must not count as passed (ADR-0005); reports and the `generated_tests` patch remain planned under ADR-0007. Refresh this draft against the code and team decisions at the eventual submission snapshot.
