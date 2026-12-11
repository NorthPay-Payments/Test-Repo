# Architecture: capabilities and technologies

**Status:** describes the Tester implementation at `db42543`. Both views use the same identifiers (A1–A2, C1–C13). Solid arrows are implemented; dashed arrows are not built (mutation testing, cut). The [Level 0](dfd-level0.md) and [Level 1](dfd-level1.md) DFDs show the same flows as data.

## Capability architecture

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 45, "rankSpacing": 60}}}%%
flowchart TB
    H["Human reviewer"]
    A1["A1 Team 4 orchestrator"]
    A2["A2 Standalone CLI"]
    E1["Model provider"]
    E2["Review workspace"]
    E3["Artifacts directory"]
    E4["JSONL step log"]
    CI["C13 Development CI"]
    subgraph CORE["Tester capabilities"]
        C1["C1 Contract validation"]
        C2["C2 Trusted configuration"]
        C3["C3 Approval, injection, dependencies and preflight"]
        C4["C4 Test generation"]
        C10["C10 Generated-code safety"]
        C6["C6 Secrets, static analysis and card logging"]
        C11["C11 Sandboxed execution"]
        C5["C5 Test run and coverage"]
        C7["C7 Mutation testing<br/>(cut)"]
        C8["C8 Verdict and reports"]
        C9["C9 Step logging"]
        C12["C12 Task budget"]
    end
    H -->|"plan approval"| A1
    A1 -->|"task, repo_path, config"| C1
    A2 -->|"task"| C1
    C1 --> C2 --> C3
    E2 -->|"HEAD"| C3
    C3 -->|"approved, testable task"| C6
    E2 -->|"history, prompt inputs, change"| C6
    C6 -->|"screened prompt inputs"| C4
    C4 -->|"prompt"| E1
    E1 -->|"reply"| C4
    C4 <-->|"candidates / problems"| C10
    C4 -->|"accepted tests"| C11
    C4 -->|"generation complete"| C6
    C6 -->|"static checks before pytest"| C5
    E2 -->|"workspace copy"| C11
    C11 --> C5
    C5 -.->|"passing baseline"| C7
    C5 -->|"results, coverage"| C8
    C5 -->|"captured output"| C6
    C6 -->|"findings"| C8
    C7 -.->|"survivors"| C8
    C12 -->|"attempts and task limits"| C4
    C12 -->|"time remaining"| C5
    C8 -->|"reports, generated_tests patch"| E3
    C8 -->|"result envelope"| A1
    CORE -->|"step lines"| E4
    A1 -->|"merge approval request"| H
```

C13 is not connected on purpose: CI checks this repository on every push, and the Tester never calls it at runtime. The merge-approval arrow is Team 4's gate, not the Tester's.

## Technology architecture

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 45, "rankSpacing": 60}}}%%
flowchart TB
    T4["A1 Team 4 manager<br/>(Govern-Repo, Python)"]
    CLI["A2 argparse CLI"]
    GEM["Gemini REST API<br/>gemini-3.5-flash-lite"]
    WS["Temporary Git clone"]
    ART["Artifacts directory<br/>(JSON reports, git patch)"]
    LOG["steps.jsonl"]
    CI["C13 GitHub Actions:<br/>pytest, Ruff, Bandit, Gitleaks"]
    subgraph TESTER["Tester: Python 3.11+ package tester_agent"]
        V["C1 Pydantic v2 models, JSON Schema"]
        CONF["C2 config.py: PyYAML, Pydantic, env overrides"]
        G["C3 guardrails, criteria parser, Git checks"]
        GEN["C4 generator.py, prompt v5, GeminiLLM (urllib) or ReplayLLM"]
        SAFE["C10 AST checks: imports, names, assertions, traceability"]
        SEC["C6 Gitleaks 8.24, secret scanner, Bandit, card_logging.py"]
        SBX["C11 sandbox.py: temp copy, unshare -n, scrubbed env, timeouts"]
        RUN["C5 pytest, pytest-cov, JUnit XML, diffparse.py"]
        MUT["C7 quality/mutation.py (empty)"]
        REP["C8 report.py, artifacts.py"]
        LOGGER["C9 StepLogger"]
        BUD["C12 budget.py: token and time limits"]
        HELP["support/tester_http.py (trusted request helper)"]
    end
    T4 -->|"adapter.run"| V
    CLI --> V
    V --> CONF --> G
    WS -->|"git rev-parse, log, diff"| G
    G --> SEC
    WS --> SEC
    SEC --> GEN
    GEN -->|"HTTPS"| GEM
    GEM --> GEN
    GEN <--> SAFE
    GEN --> SBX
    HELP --> SBX
    WS -->|"copied"| SBX
    SBX --> RUN
    RUN -.-> MUT
    RUN --> REP
    SEC --> REP
    BUD --> GEN
    BUD --> RUN
    RUN -->|"captured output"| SEC
    REP --> ART
    REP -->|"result dict"| T4
    LOGGER --> LOG
```

## Capabilities, technologies and status

Paths are relative to `src/tester_agent/`.

| ID | Capability | Technologies and modules | Status |
| --- | --- | --- | --- |
| A1 | Team 4 orchestrator | `adapter.run(task, repo_path, config)` returns a result dict; Team 4 routes on status and first error. | Implemented; confirmed by Team 4 (S0.6) and in its live runs. |
| A2 | Standalone CLI | `cli.py` (`tester-agent validate`, `tester-agent run`). | Implemented. |
| C1 | Contract validation | `contract/models.py`, `contract/validation.py`; Pydantic v2; schemas in `contracts/`. ADR-0006. | Implemented. |
| C2 | Trusted configuration | `config.py`; PyYAML; environment overrides (`TESTER_LLM`, `TESTER_GEMINI_MODEL`, `TESTER_CONFIG`); key only from `GEMINI_API_KEY`. | Implemented. |
| C3 | Approval and guardrails | Plan approval, criteria injection screening, protected branch, `HEAD` = `base_commit`, test-write scope, EARS testability and dependency screening before generation. | Implemented (including S0.7). |
| C4 | Test generation | `generation/generator.py`, `llm/clients.py`, `prompts/test_generation.v5.md`; up to 1 + `max_iterations` attempts with feedback; untestable criteria listed with a reason. ADR-0003. | Implemented. Ollama is not built (returns `provider_unavailable`). |
| C5 | Test run and coverage | `execution/runner.py` (pytest, JUnit XML, flaky reruns), `execution/diffparse.py` (change since `base_commit`), pytest-cov changed-line coverage (threshold 80 %). | Implemented. |
| C6 | Security scanning | `security/secret_scan.py` (Gitleaks history gate, line scanner on prompt inputs and added lines, masked findings), `security/static_analysis.py` (Bandit, blocking on added lines), `security/card_logging.py` (static logging rule and masked findings from captured output). | Implemented (including S4.3). |
| C7 | Mutation testing | `quality/mutation.py`. ADR-0004: a survivor on a changed line will make the run inconclusive (#59). | Cut (S3.1, 2026-12-10); reported as `not_run`, optional. |
| C8 | Verdict and reports | `reporting/report.py` (defects, verdict, status mapping; ADR-0005), `reporting/artifacts.py` (reports and `generated_tests.patch`; ADR-0007). | Implemented. |
| C9 | Step logging | `step_logger.py`, JSONL. | Implemented. |
| C10 | Generated-code safety | AST checks in `generation/generator.py`, paths in `guardrails/scope.py`: allowed imports only, no `eval`/`exec`/dynamic imports, no private names, at least one assertion per test, every test traced to a criterion. | Implemented. |
| C11 | Sandboxed execution | `tools/sandbox.py`: temporary copy, network namespace (`unshare` on Linux), scrubbed environment, allowlisted commands with timeouts; refuses to run without isolation. | Implemented (Linux/WSL2). |
| C12 | Budget | `max_iterations` caps attempts; tokens and seconds are measured and reported. ADR-0007. | Implemented (S0.8): `budget.py` enforces envelope limits, gates repair attempts and reserves time for reporting. |
| C13 | Development CI | `.github/workflows/ci.yml`. | Implemented; not part of the runtime. |

The [December 11 synthetic-fixture evaluation](../../evaluation/results/2026-12-11-sprint3.md) averaged 3,499 tokens and 6.3 seconds per run on the v1.0.0 tag.

## Memory design

| Storage | Contents | Lifetime |
| --- | --- | --- |
| In-process state | Task, settings, criteria, prompts, candidate tests, results. | One call. The Tester has no memory across runs. |
| Review workspace (D2) | Team 4's clone with the Builder's uncommitted change. Read only. | Deleted by Team 4 after the call. |
| Sandbox copy (D5) | Workspace copy plus generated tests and helper. | Deleted at the end of the test run, even on error. |
| Artifacts and step log (D3, D4) | Reports, `generated_tests.patch`, `steps.jsonl` under `<root>/<run_id>/<task_id>/`. Secret findings are masked; no key or card value is written. | Kept under Team 4's artifact root; retention is Team 4's choice. |
| Recordings (D1) | Recorded model replies for `mock`/`replay` (tests, CI, offline demos). | Committed in `evaluation/recordings/`; synthetic data only. |
