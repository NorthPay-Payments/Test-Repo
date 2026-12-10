# Architecture: capabilities and technologies

**Status: S6.2 working draft.** Both views describe local `main` at `40cd9d1` and the intended integrations. Integrated capabilities include preflight, criterion testability and replay-backed generation. Secret scanning, Bandit and verdict rules are standalone. The [Level 0](dfd-level0.md) and [Level 1](dfd-level1.md) DFDs show the boundary flows and their decomposition.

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
        C4["C4 Criterion testability and test generation"]
        C5["C5 Test execution and coverage"]
        C6["C6 Security scanning<br/>standalone secret and Bandit scanners"]
        C7["C7 Mutation testing"]
        C8["C8 Result construction<br/>standalone verdict rules and planned reports"]
        C9["C9 Step logging"]
        C10["C10 Generated-code safety and imports"]
        C11["C11 Tool sandboxing"]
        C12["C12 Budget enforcement"]
        REPLAY["Local recorded replies"]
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
    C3 -->|"artifact-directory or preflight rejection"| C8
    E2 -->|"workspace HEAD when configured"| C3
    E2 -->|"source and local module inputs"| C4
    E2 -.->|"working-tree diff for scope verification"| C3
    C2 -->|"provider settings and approved dependencies"| C4
    REPLAY -->|"recorded reply"| C4
    C3 -->|"approval and preflight events"| C9
    C4 -->|"testability, provider, generation and checks-not-run events"| C9
    C4 -->|"status, summary, errors and attempts"| C8
    C3 -->|"effective test-write scope and criteria"| C4
    C6 -.->|"proposed pre-model security decision"| C4
    C4 -.->|"prompt"| E1
    E1 -.->|"generated test source"| C4
    C4 -->|"test candidates"| C10
    C10 -->|"validated candidates or problems"| C4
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
        G["C3 preflight.py, scope.py and adapter.py"]
        GEN["C4 criteria.py, generator.py and ReplayLLM"]
        RECORDINGS["Local replay recording files"]
        RUN["C5 pytest, pytest-cov and diff parser"]
        SEC["C6 secret_scan.py and static_analysis.py<br/>standalone Gitleaks, line scanning and Bandit"]
        MUT["C7 changed-line mutator"]
        REPORT["C8 Result models and standalone report.py rules<br/>check aggregation and reports planned"]
        LOGGER["C9 StepLogger"]
        SAFE["C10 AST and import restrictions"]
        SANDBOX["C11 Planned subprocess sandbox"]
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
    G -->|"artifact-directory or preflight rejection"| REPORT
    WS -->|"workspace HEAD when configured"| G
    WS -->|"source and local module inputs"| GEN
    WS -.->|"working-tree diff for scope verification"| G
    CONF -->|"provider settings and approved dependencies"| GEN
    RECORDINGS -->|"recorded reply"| GEN
    G -->|"approval and preflight events"| LOGGER
    GEN -->|"testability, provider, generation and checks-not-run events"| LOGGER
    GEN -->|"status, summary, errors and attempts"| REPORT
    G -->|"effective test-write scope and criteria"| GEN
    SEC -.->|"proposed pre-model security decision"| GEN
    GEN -.->|"prompt"| PROVIDER
    PROVIDER -.->|"generated test source"| GEN
    GEN -->|"test candidates"| SAFE
    SAFE -->|"validated candidates or problems"| GEN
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

Bundled arrows keep distinct inputs and events on one connection. Addressable task rejections and invalid supplied artifact directories can return before pipeline entry, so they produce no pipeline step lines. After approval and preflight, the pipeline checks criterion testability. Both `mock` and `replay` select `ReplayLLM`, which reads a local recording. Gemini and Ollama return `provider_unavailable`. Successful generation logs `checks / not_run` and returns `needs_clarification / inconclusive` with zero tests run. Result construction receives status, summary, errors and generation attempts where applicable. The standalone verdict rules receive no pipeline check evidence at this baseline.

C13 is intentionally disconnected from runtime capabilities: GitHub Actions invokes development checks on the repository independently, and the Tester pipeline does not invoke that CI job or consume its results as runtime scan findings. Dashed merge request and decision arrows describe the separate Team 4 orchestration workflow, not a gate implemented by the Tester.

## Capability-to-technology mapping and box descriptions

Module paths are relative to `src/tester_agent/`. **Implemented** describes flows used by the current pipeline or entry points. **Standalone** describes callable components awaiting pipeline integration. **Planned** describes intended flows and capabilities.

| ID | Capability / box | Technologies, components and status |
| --- | --- | --- |
| A1 | Team 4 orchestrator | Plain Python `adapter.run(task, repo_path, config)` returns an addressable result dict. Implemented Tester adapter; Team 4 owns orchestration, plan-approval capture and the separate human merge gate. Frozen contract and ADR-0006. |
| A2 | Standalone CLI | `cli.py`, `argparse`, `tester-agent validate/run`: implemented. |
| C1 | Contract validation | `contract/models.py`, `contract/validation.py`, Pydantic v2 and generated JSON Schema: implemented; ADR-0006. |
| C2 | Trusted configuration | `config.py`, PyYAML, Pydantic and selected environment overrides are implemented. Local settings include the provider, recording directory, prompt template and check settings. The adapter uses Team 4’s separate workspace path and trusted config, including approved dependencies. The standalone CLI reads the configured approvals file. Automatic `.env` loading remains unimplemented. |
| C3 | Approval and guardrails | `adapter.py` checks a supplied artifact directory before entering the pipeline. `guardrails/preflight.py`, `guardrails/scope.py` and `tools/git.py` support integrated approval, protected target branch, comparison of workspace HEAD to a configured base commit, and effective test-write scope checks. Working-tree change-scope checks and pre-model protection remain planned. |
| C4 | Criterion testability and test generation | `generation/criteria.py`, `generation/generator.py` and `llm/clients.py` implement criterion parsing, clarification and replay-backed generation. The versioned template uses criteria and API shapes from top-level workspace Python files. `MockLLM` is a standalone test client. ADR-0003 selects Gemini and Ollama for future provider integration. |
| C5 | Test execution and coverage | `execution/runner.py` and `execution/diffparse.py` are empty placeholders. Runtime pytest, pytest-cov and changed-line coverage are planned. Trusted `check_commands` awaits the execution integration. ADR-0002 is **Proposed**. |
| C6 | Security scanning | `security/secret_scan.py` has standalone masked line scanning and redacted Gitleaks scanning. `security/static_analysis.py` has standalone Bandit scanning with optional added-line classification. The pipeline invokes neither scanner. C13 is separate development CI. |
| C7 | Mutation testing | `quality/mutation.py` is empty; built-in changed-line mutation is planned under **Proposed** ADR-0004. |
| C8 | Verdict and reporting | `pipeline.py`, `adapter.py` and the result models construct and validate current envelopes. Standalone `reporting/report.py` evaluates supplied check records and defects and maps verdicts to shared statuses and error codes under ADR-0005. Collecting evidence, invoking the rules and emitting reports and patches remain planned. ADR-0007 describes the artifact handoff. |
| C9 | Step logging | `step_logger.py` appends pipeline validation, approval, preflight, testability and provider failure events, generation outcomes and `checks / not_run` after successful generation. |
| C10 | Generated-code safety | `generation/generator.py` and `guardrails/scope.py` implement in-memory validation of candidate paths, syntax, AST, imports and criterion traceability. Import checks use local modules and trusted approved dependencies. Future test writes must satisfy both `tests/` and `constraints.allowed_paths`. |
| C11 | Tool sandboxing | `tools/sandbox.py` is an empty placeholder. `tools/git.py` currently supports HEAD inspection for C3. General test command execution, timeouts and sandboxing remain planned. |
| C12 | Budget enforcement | The pipeline measures elapsed seconds, counts generation attempts, caps repairs with `max_iterations` and reports zero tokens on the replay path. Time and token enforcement and check prioritization remain planned under ADR-0007. |
| C13 | Development CI | `.github/workflows/ci.yml` configures Ruff, Bandit and a downloaded Gitleaks CLI for the development repository. These CI checks are not the runtime scanner. |
| Human reviewer | Human authority | Team 4 records plan approval and owns the separate merge approval gate. The Tester checks the plan record; it does not grant either approval. |
| Local trusted settings / local YAML and environment | Configuration source | Local YAML and environment settings are read by the Tester; standalone approval records come from the configured file. Team 4 approval arrives in its trusted config argument. |
| External model provider / Gemini or Ollama | Model boundary | Intended external or local-service provider interaction; no actual external provider call is implemented in this pipeline. |
| Review workspace / temporary Git workspace | Working data | Team 4 supplies `repo_path` for the disposable workspace. Preflight reads HEAD when configured and generation reads source and local module inputs. Working-tree diff extraction and generated test writes remain planned. |
| Artifacts directory | Persistent output root | Team 4 can supply a trusted directory outside the temporary workspace. Reports and `generated_tests` patch are planned. Current envelopes have an empty artifact list. |
| JSONL step log / `steps.jsonl` | Logging storage | The log is physically under the configured artifacts root and is logically shown separately; see memory design. |
| Local recorded replies / replay recording files | Replay input | `ReplayLLM` reads a ticket-and-task recording or ticket-level fallback from the configured recording directory. Prompts and generated candidates stay in memory during the call. |
| Tester capabilities / Tester Python components | Diagram grouping | Groups Tester responsibilities or their intended technologies; it is not an additional process or data store. |

Python 3 is the runtime; `pyproject.toml` requires Python 3.11 or newer, while CI uses Python 3.12. ADR-0001 records the decision process; ADRs 0002–0007 provide the technology and integration decisions above. Accepted design choices do not imply their implementation is complete.

## Memory design

| Storage | Contents and ownership | Retention and retrieval |
| --- | --- | --- |
| Short-term in-process state | Parsed task and criteria, trusted configuration, approval result, replay prompts, generated candidates, timer and result data live in the Tester during a call. | The state is transient. Local recording files can outlive the call. No cross-run agent memory is implemented. |
| Temporary review workspace | Team 4 supplies the clone with the uncommitted Builder patch. Preflight may read HEAD and generation reads top-level Python source and local module inputs. Test writes and retrieval for execution remain planned. | Team 4 deletes the workspace after the call under the frozen contract. |
| Artifacts and JSONL step log | The log uses Team 4’s supplied artifact root or the configured local fallback. `StepLogger` appends run ID, task ID, step and outcome to `<root>/<run_id>/<task_id>/steps.jsonl`. Reports and generated-test patches remain planned. | The log can be read from that path. Current results carry no log URI. Future artifact URIs are relative to the trusted root. Retention, access and cleanup still need agreement. |

The intended security design avoids retaining raw credentials, payment card values, source context or prompts in logs and reports unless explicitly authorized and safely handled; runtime scanning and masking are not yet integrated, so this is a requirement, not a present guarantee. No persistent agent-memory subsystem is assumed.

## Remaining decisions and integration limitations

- Agree on the pre-model decision interface, enforcement and contract result mapping before enabling external provider calls.
- The standalone Gitleaks scanner can snapshot uncommitted changes in an isolated clone. Pipeline integration still needs to verify history availability, tool availability and patch coverage in Team 4’s workspace.
- Bandit can flag Medium and High findings on added lines as blocking while retaining severity on unchanged lines. The standalone verdict rules block supplied Medium or higher defects, and the frozen contract bars High defects in a `succeeded` result. Agree how unchanged-line High findings enter verdict and contract reporting while preserving severity.
- The trusted output-root owner, retention and access policies, final pre-model protections, and runtime availability of tools require confirmation. Required security checks that cannot run must not be reported as passed.
