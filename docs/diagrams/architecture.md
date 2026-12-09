# Architecture: capabilities and technologies

**Status: S6.2 working draft**, reviewed against local `main` snapshot `4424251`. The views describe both the integrated walking skeleton and intended architecture. S1.1, S4.1 and S4.2 are separate unmerged PR work. These are architecture views, not execution sequences; see the [Level 0](dfd-level0.md) and [Level 1](dfd-level1.md) DFDs for external data flows.

## Capability architecture

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 45, "rankSpacing": 65}}}%%
flowchart TB
    H["Human reviewer"]
    A1["A1 Team 4 orchestrator"]
    A2["A2 Standalone CLI"]
    S["Local trusted settings"]
    E1["External model provider"]
    E2["Review workspace"]
    E3["Artifacts directory"]
    E4["JSONL step log"]
    CI["C13 Development CI"]
    subgraph CORE["Tester capabilities"]
        C1["C1 Contract validation"]
        C2["C2 Trusted configuration"]
        C3["C3 Approval and guardrails"]
        C4["C4 Test generation"]
        C5["C5 Test execution and coverage"]
        C6["C6 Runtime security scanning"]
        C7["C7 Mutation testing"]
        C8["C8 Verdict and reporting"]
        C9["C9 Step logging"]
        C10["C10 Generated-code safety and imports"]
        C11["C11 Tool sandboxing"]
        C12["C12 Budget enforcement"]
        M["Internal MockLLM probe"]
    end
    H -->|"plan approval record"| A1
    A1 -->|"task envelope"| C1
    A1 -->|"repo_path argument<br/>trusted config argument"| C2
    A2 -->|"task envelope"| C1
    S -->|"local settings"| C2
    C1 -->|"validated task"| C3
    C1 -->|"addressable rejection details"| C8
    C1 -->|"validation passed event"| C9
    C2 -->|"trusted approval and settings"| C3
    C3 -->|"approval block reason"| C8
    C3 -->|"approved mock path"| M
    C3 -->|"approval passed or blocked event<br/>checks not run event after mock probe"| C9
    C3 -->|"approved mock path<br/>checks not run"| C8
    C3 -.->|"authorized scope and criteria"| C4
    C6 -.->|"proposed pre-model security decision"| C4
    C4 -.->|"prompt"| E1
    E1 -.->|"generated test source"| C4
    C4 -.->|"generated test source"| C10
    C10 -.->|"validated test files"| E2
    E2 -.->|"source, tests and diff"| C5
    E2 -.->|"changed files and history"| C6
    C5 -.->|"baseline test result"| C7
    C11 -.->|"tool execution boundary"| C5
    C12 -.->|"budget constraints"| C4
    C12 -.->|"budget constraints"| C5
    C5 -.->|"test and coverage results"| C8
    C6 -.->|"security findings"| C8
    C7 -.->|"mutation results"| C8
    C8 -.->|"reports and generated_tests patch"| E3
    C8 -->|"result envelope"| A1
    C9 -->|"JSONL step lines"| E4
    A1 -.->|"merge approval request"| H
    H -.->|"merge approval decision"| A1
```

**Legend:** Boxes are capabilities, entry points or external actors/stores as identified in the table below. Solid arrows represent implemented data flows at the reviewed Tester snapshot when the path is reached; dashed arrows represent planned flows or a separate Team 4 workflow outside this Tester's implementation. No color has a distinct meaning. C13 is development CI and does not represent a Tester runtime scan. An unconnected box is a boundary or capability whose relevant internal interactions are explained in the table, not a claim of completed integration.

## Technology architecture

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 45, "rankSpacing": 65}}}%%
flowchart TB
    H["Human reviewer"]
    T4["A1 Team 4 orchestrator"]
    CLI["A2 argparse CLI"]
    CFG["Local YAML and environment"]
    PROVIDER["External Gemini or Ollama"]
    WS["Temporary Git workspace"]
    ART["Persistent artifacts directory"]
    LOG["steps.jsonl"]
    CI["C13 GitHub Actions: Ruff, Bandit, Gitleaks"]
    subgraph TESTER["Tester Python components"]
        V["C1 Pydantic models and validation"]
        CONF["C2 config.py: PyYAML and Pydantic"]
        G["C3 preflight.py and adapter.py"]
        GEN["C4 generator.py and LLMClient"]
        MOCK["Internal MockLLM"]
        RUN["C5 pytest, pytest-cov and diff parser"]
        SEC["C6 Bandit, Gitleaks and Luhn scanner"]
        MUT["C7 changed-line mutator"]
        REPORT["C8 result models and report.py"]
        LOGGER["C9 StepLogger"]
        SAFE["C10 AST and import restrictions"]
        SANDBOX["C11 subprocess and Git wrappers"]
        BUDGET["C12 budget controls"]
    end
    H -->|"plan approval record"| T4
    T4 -->|"task envelope"| V
    T4 -->|"repo_path argument<br/>trusted config argument"| CONF
    CLI -->|"task envelope"| V
    CFG -->|"YAML settings and environment overrides"| CONF
    V -->|"validated task"| G
    V -->|"addressable rejection details"| REPORT
    V -->|"validation passed event"| LOGGER
    CONF -->|"approval and settings"| G
    G -->|"approval block reason"| REPORT
    G -->|"fixed probe string"| MOCK
    G -->|"approval passed or blocked event<br/>checks not run event after mock probe"| LOGGER
    G -->|"approved mock path<br/>checks not run"| REPORT
    G -.->|"scope and criteria"| GEN
    SEC -.->|"proposed pre-model security decision"| GEN
    GEN -.->|"prompt"| PROVIDER
    PROVIDER -.->|"generated test source"| GEN
    GEN -.->|"generated test source"| SAFE
    SAFE -.->|"validated test files"| WS
    WS -.->|"source, tests and diff"| RUN
    WS -.->|"changed files and history"| SEC
    RUN -.->|"baseline test result"| MUT
    SANDBOX -.->|"tool execution boundary"| RUN
    BUDGET -.->|"budget constraints"| GEN
    BUDGET -.->|"budget constraints"| RUN
    RUN -.->|"test and coverage results"| REPORT
    SEC -.->|"security findings"| REPORT
    MUT -.->|"mutation results"| REPORT
    REPORT -.->|"reports and generated_tests patch"| ART
    REPORT -->|"result envelope"| T4
    LOGGER -->|"JSONL step lines"| LOG
    T4 -.->|"merge approval request"| H
    H -.->|"merge approval decision"| T4
```

**Legend:** Boxes name concrete or selected technologies, module groups, actors or stores. Matching A/C identifiers connect this view to the capability view and table. Solid arrows show implemented Tester data flows at the snapshot when reached; dashed arrows show planned integrations or the separate Team 4 merge workflow. No color has a distinct meaning. C13 is an independent development workflow; it is not an invoked Tester runtime component. Technology boxes describing empty modules or proposed tools are planned, as specified below.

Parallel labels for the same source and destination are bundled into single arrows; their listed inputs or events remain distinct. The validation-to-result path applies only when a rejected task has usable run and task identifiers; otherwise the adapter raises and Team 4 handles the exception. The approved mock path calls the mock and then records checks as not run before constructing an inconclusive result. The mock response is ignored and does not determine the verdict. Validation logging occurs after the pipeline is entered; adapter rejections before then produce no pipeline step log. Approval logging records passed or blocked, and the checks-not-run event follows the approved mock probe.

C13 is intentionally disconnected from runtime capabilities: GitHub Actions invokes development checks on the repository independently, and the Tester pipeline does not invoke that CI job or consume its results as runtime scan findings. Dashed merge request and decision arrows describe the separate Team 4 orchestration workflow, not a gate implemented by the Tester.

## Capability-to-technology mapping and box descriptions

All `src/` paths are under `src/tester_agent/`. **Implemented** means present at the snapshot; **partial** means only the stated subset works; **planned** means not integrated. The unmerged PRs do not change this snapshot.

| ID | Capability / box | Technologies, components and status |
| --- | --- | --- |
| A1 | Team 4 orchestrator | Plain Python `adapter.run(task, repo_path, config)` returns an addressable result dict. Implemented Tester adapter; Team 4 owns orchestration, plan-approval capture and the separate human merge gate. Frozen contract and ADR-0006. |
| A2 | Standalone CLI | `cli.py`, `argparse`, `tester-agent validate/run`: implemented. |
| C1 | Contract validation | `contract/models.py`, `contract/validation.py`, Pydantic v2 and generated JSON Schema: implemented; ADR-0006. |
| C2 | Trusted configuration | `config.py`, PyYAML, Pydantic and environment overrides: implemented. Team 4's argument is separate from local settings; standalone approval records come from a configured file. `python-dotenv` is declared, but automatic `.env` loading is not implemented in the reviewed source; secrets may be supplied through the environment. |
| C3 | Approval and guardrails | `guardrails/preflight.py` checks the trusted `PLAN_APPROVAL` record; `adapter.py` validates a supplied artifact directory. `guardrails/scope.py` is empty; protected branch, commit, write-scope, injection and dependency checks are planned. Approval is checked before the mock call, though validation and logging can happen earlier. |
| C4 | Test generation | `llm/clients.py` provides the interface and internal `MockLLM`; its fixed-string probe is implemented, with no network or key. `generation/criteria.py` and `generation/generator.py` are empty. S1.1 is unmerged. ADR-0003 selects Gemini as the real default, Ollama as fallback and replay for evaluation; these providers are not implemented in the pipeline. |
| C5 | Test execution and coverage | `execution/runner.py`, `execution/diffparse.py`, `tools/git.py`: empty. pytest and pytest-cov are development dependencies; JUnit and changed-line coverage are planned runtime use. ADR-0002 is **Proposed**. |
| C6 | Runtime security scanning | `security/secret_scan.py` and `security/static_analysis.py` are empty at the snapshot. Gitleaks, Luhn/masking and Bandit checks are planned runtime capabilities; S4.1/S4.2 are unmerged PR work. The separate CI scan is C13. |
| C7 | Mutation testing | `quality/mutation.py` is empty; built-in changed-line mutation is planned under **Proposed** ADR-0004. |
| C8 | Verdict and reporting | `pipeline.py`, `adapter.py` and result models construct and validate skeleton results; `reporting/report.py` is empty. Full verdict, reports and patch are planned. ADR-0005 maps the verdict to shared status; required checks not run cannot pass. ADR-0007 describes artifacts. |
| C9 | Step logging | `step_logger.py` appends JSONL validation and approval events, and checks-not-run on the approved mock path. This does not mean every planned stage logs. |
| C10 | Generated-code safety | `generation/generator.py` is empty; AST validation and import restrictions are planned. Intended test writes must satisfy both `tests/` and `constraints.allowed_paths`. |
| C11 | Tool sandboxing | `tools/sandbox.py` and `tools/git.py` are empty; subprocess execution without a shell, timeouts and trusted command restrictions are planned. No stronger isolation guarantee is established here. |
| C12 | Budget enforcement | The skeleton records elapsed seconds and returns zero mock token/iteration metrics; full token/time enforcement and check prioritization are planned under ADR-0007. |
| C13 | Development CI | `.github/workflows/ci.yml` configures Ruff, Bandit and a downloaded Gitleaks CLI for the development repository. These CI checks are not the runtime scanner. |
| Human reviewer | Human authority | Team 4 records plan approval and owns the separate merge approval gate. The Tester checks the plan record; it does not grant either approval. |
| Local trusted settings / local YAML and environment | Configuration source | Local YAML and environment settings are read by the Tester; standalone approval records come from the configured file. Team 4 approval arrives in its trusted config argument. |
| External model provider / Gemini or Ollama | Model boundary | Intended external or local-service provider interaction; no actual external provider call is implemented in this pipeline. |
| Review workspace / temporary Git workspace | Working data | Team 4 supplies `repo_path` to a disposable review workspace. Source reads, generated test writes and diff analysis are planned. |
| Artifacts directory | Persistent output root | Team 4 can supply a trusted directory outside the temporary workspace. Reports and `generated_tests` patch are planned; current skeleton returns no artifact URIs. |
| JSONL step log / `steps.jsonl` | Logging storage | The log is physically under the configured artifacts root and is logically shown separately; see memory design. |
| Internal MockLLM probe / MockLLM | In-process provider probe | Returns the default empty response, which the pipeline ignores; it is not test generation. |
| Tester capabilities / Tester Python components | Diagram grouping | Groups Tester responsibilities or their intended technologies; it is not an additional process or data store. |

Python 3 is the runtime; `pyproject.toml` requires Python 3.11 or newer, while CI uses Python 3.12. ADR-0001 records the decision process; ADRs 0002–0007 provide the technology and integration decisions above. Accepted design choices do not imply their implementation is complete.

## Memory design

| Storage | Contents and ownership | Retention and retrieval |
| --- | --- | --- |
| Short-term in-process state | Parsed task, trusted configuration, approval result, timer, fixed mock probe and result data exist in the Tester process during a call. The current pipeline does not build a conversation memory or store model-generated tests. | Transient for the process/call; no cross-run retrieval subsystem is implemented. |
| Temporary review workspace | Team 4 supplies and owns the temporary clone containing the Builder patch. Planned generated tests would be written only within the authorized test scope and read back for execution. | Under the frozen contract Team 4 deletes the workspace after the call. The path is passed as `repo_path`; the current pipeline does not read its source or diff. |
| Artifacts and JSONL step log | Team 4 may supply a persistent artifact root; otherwise the Tester uses its configured root for the step log. The skeleton appends run ID, task ID, step and outcome to `<root>/<run_id>/<task_id>/steps.jsonl`. Reports and generated-test patches are planned, not currently produced. | The log can be read from that filesystem path; the skeleton returns no log URI. Intended future artifacts have URIs relative to the trusted root. The owner of the configured root controls access and retention; exact retention periods, cleanup and access policies are unspecified and require agreement. |

The intended security design avoids retaining raw credentials, payment card values, source context or prompts in logs and reports unless explicitly authorized and safely handled; runtime scanning and masking are not yet integrated, so this is a requirement, not a present guarantee. No persistent agent-memory subsystem is assumed.

## Remaining decisions and integration limitations

- The pre-model security interface and its enforcement are proposed, pending integration agreement. This view does not settle detailed execution order.
- Gitleaks history scanning depends on the review workspace containing the necessary trusted base-to-head commit history; the contract's workspace describes an uncommitted Builder patch. Availability and handling of that history, including changes not yet committed, remain integration limitations to resolve without claiming history scanning covers data it cannot see.
- An unchanged-line High Bandit finding may be internally nonblocking under the S4.2 design, while the frozen contract restricts High defects in a `succeeded` result. Resolution requires the agreed contract decision process; severity must not be silently changed.
- The trusted output-root owner, retention and access policies, final pre-model protections, and runtime availability of tools require confirmation. Required security checks that cannot run must not be reported as passed.
