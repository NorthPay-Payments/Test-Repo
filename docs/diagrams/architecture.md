# Architecture: capabilities and technologies

**Status:** describes `v1.0.0` (`b360e5e`, 2026-12-11). `main` differs from the tag only by #93, which names the criterion of each flaky test in the report; it changes no flow shown here. Both views use the same identifiers (A1–A2, C1–C14). Read them side by side: each capability on the left is delivered by the component with the same ID on the right, so swapping a tool changes one box, and the table below says what else it touches. The [Level 0](dfd-level0.md) and [Level 1](dfd-level1.md) DFDs show the same flows as data.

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
        C3["C3 Approval and guardrails"]
        C4["C4 Test generation"]
        C10["C10 Generated-code safety"]
        C6["C6 Security scanning"]
        C11["C11 Sandboxed execution"]
        C5["C5 Test run and coverage"]
        C7["C7 Mutation testing<br/>(cut)"]
        C8["C8 Verdict and reports"]
        C9["C9 Step logging"]
        C12["C12 Budget"]
        C14["C14 Dependency check"]
    end
    H -->|"plan approval"| A1
    A1 -->|"task, repo_path, config"| C1
    A2 -->|"task"| C1
    C1 -->|"valid task"| C2
    C2 -->|"task, trusted settings"| C3
    E2 -->|"HEAD"| C3
    C3 -->|"approved, testable task<br/>(no injection in criteria)"| C6
    E2 -->|"history, prompt inputs, change"| C6
    C6 -->|"screened prompt inputs"| C14
    E2 -->|"change"| C14
    C14 -->|"approved packages only"| C4
    C4 -->|"prompt"| E1
    E1 -->|"reply"| C4
    C4 <-->|"candidates / problems"| C10
    C4 -->|"accepted tests"| C11
    E2 -->|"workspace copy"| C11
    C11 -->|"isolated test command"| C5
    C5 -.->|"passing baseline"| C7
    C5 -->|"captured output"| C6
    C5 -->|"results, attribution, coverage"| C8
    C6 -->|"findings"| C8
    C7 -.->|"survivors"| C8
    C12 -->|"repair gate, token limit"| C4
    C12 -->|"time limit per run"| C5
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
        G["C3 preflight.py (approval, injection), scope.py, criteria.py, git.py"]
        GEN["C4 generator.py, prompt v5, GeminiLLM (urllib) or ReplayLLM"]
        SAFE["C10 AST checks: imports, names, undefined names, assertions, traceability"]
        SEC["C6 Gitleaks 8.24, line secret scanner, Bandit, card_logging.py"]
        SBX["C11 sandbox.py: temp copy, unshare -n, scrubbed env, timeouts"]
        RUN["C5 pytest, pytest-cov, JUnit XML, diffparse.py,<br/>pytest_attribution.py"]
        MUT["C7 quality/mutation.py (empty)"]
        REP["C8 report.py, artifacts.py"]
        LOGGER["C9 StepLogger"]
        BUD["C12 budget.py: Budget, repair_gate"]
        DEP["C14 dependencies.py: imports and manifests<br/>vs approved_dependencies"]
        HELP["support/tester_http.py (trusted request helper)"]
    end
    T4 -->|"adapter.run"| V
    CLI -->|"task JSON file"| V
    V -->|"TaskEnvelope"| CONF
    CONF -->|"envelope, TesterConfig"| G
    WS -->|"git rev-parse, log, diff"| G
    G -->|"approved task, criteria"| SEC
    WS -->|"history, added lines"| SEC
    SEC -->|"masked prompt inputs"| DEP
    WS -->|"diff, manifests"| DEP
    DEP -->|"checked change"| GEN
    GEN -->|"HTTPS"| GEM
    GEM -->|"JSON reply, token counts"| GEN
    GEN <-->|"test source / problems"| SAFE
    GEN -->|"accepted test files"| SBX
    HELP -->|"tests/tester_http.py"| SBX
    WS -->|"copied"| SBX
    SBX -->|"pytest command, timeout"| RUN
    RUN -.->|"passing baseline"| MUT
    RUN -->|"captured output"| SEC
    RUN -->|"JUnit results, attribution, coverage"| REP
    SEC -->|"masked findings"| REP
    BUD -->|"repair gate, token limit"| GEN
    BUD -->|"seconds left per run"| RUN
    REP -->|"report JSON, generated_tests.patch"| ART
    REP -->|"result dict"| T4
    LOGGER -->|"one JSON line per step"| LOG
```

## Legend

| Notation | Meaning |
| --- | --- |
| Box with an ID (C1–C14) | A Tester capability (left view) or the component that delivers it (right view). The same ID marks the same thing in both views and in the table below. |
| A1, A2 | The two ways the Tester is started: Team 4's orchestrator, or our CLI. |
| Box with no ID | Outside the Tester: the human reviewer, the model provider, the workspace Team 4 prepares, and where outputs are written. |
| Group box (`Tester capabilities`, `Tester`) | The Tester's boundary (the `tester_agent` package). |
| Solid arrow | Implemented. The label names the data that flows, not the action. |
| Dashed arrow | Not built: mutation testing (C7) was cut on 2026-12-10, so its input and output are shown dashed. |
| Two-way arrow | A loop: generated tests go to the safety checks (C10) and problems come back as feedback. |
| C13 with no arrows | CI checks this repository on every push but is never called at run time. |

`support/tester_http.py` (no ID) is a fixed request helper written by Team 3, not by the model. It is copied into the sandbox so generated tests can send headers without importing network modules.

## Capabilities, technologies and status

Paths are relative to `src/tester_agent/`.

| ID | Capability | Technologies and modules | Status |
| --- | --- | --- | --- |
| A1 | Team 4 orchestrator | `adapter.run(task, repo_path, config)` returns a result dict; Team 4 routes on status and first error. | Implemented; confirmed by Team 4 (S0.6) and in its live runs. |
| A2 | Standalone CLI | `cli.py` (`tester-agent validate`, `tester-agent run`). | Implemented. |
| C1 | Contract validation | `contract/models.py`, `contract/validation.py`; Pydantic v2; schemas in `contracts/`. ADR-0006. | Implemented. |
| C2 | Trusted configuration | `config.py`; PyYAML; environment overrides (`TESTER_LLM`, `TESTER_GEMINI_MODEL`, `TESTER_CONFIG`); key only from `GEMINI_API_KEY`. | Implemented. |
| C3 | Approval and guardrails | `guardrails/preflight.py`, `guardrails/scope.py`, `generation/criteria.py`: plan approval, injection screening of the acceptance criteria (RT-4, `suspected_prompt_injection`), protected branch, `HEAD` = `base_commit`, test-write scope, EARS testability. | Implemented (injection: S0.7, #76). |
| C4 | Test generation | `generation/generator.py`, `llm/clients.py`, `prompts/test_generation.v5.md`; up to 1 + `max_iterations` attempts with feedback; untestable criteria listed with a reason. ADR-0003. | Implemented. Ollama is not built (returns `provider_unavailable`). |
| C5 | Test run and coverage | `execution/runner.py` (pytest, JUnit XML, flaky reruns, captured output kept for C6), `execution/pytest_attribution.py` (where a failure came from: the product, or the generated test's own code, which is inconclusive and never a defect), `execution/diffparse.py` (change since `base_commit`), pytest-cov changed-line coverage (threshold 80 %). | Implemented (attribution: #78). |
| C6 | Security scanning | `security/secret_scan.py` (Gitleaks history gate, line scanner on prompt inputs and added lines, masked findings), `security/static_analysis.py` (Bandit, blocking on added lines), `security/card_logging.py` (RT-1: a card field passed to a log call on an added line, and card numbers in the tests' captured output; failure messages masked). | Implemented (card logging: S4.3, #77). |
| C7 | Mutation testing | `quality/mutation.py`. ADR-0004: a survivor on a changed line will make the run inconclusive (#59). | Cut (S3.1, 2026-12-10); reported as `not_run`, optional. |
| C8 | Verdict and reports | `reporting/report.py` (defects, verdict, status mapping; ADR-0005), `reporting/artifacts.py` (reports and `generated_tests.patch`; ADR-0007). | Implemented. |
| C9 | Step logging | `step_logger.py`, JSONL. | Implemented. |
| C10 | Generated-code safety | AST checks in `generation/generator.py`, paths in `guardrails/scope.py`: allowed imports only, no `eval`/`exec`/dynamic imports, no private names, no name the file never defines or imports, at least one assertion per test, every test traced to a criterion. | Implemented (undefined names: #80). |
| C11 | Sandboxed execution | `tools/sandbox.py`: temporary copy, network namespace (`unshare` on Linux), scrubbed environment, allowlisted commands with timeouts; refuses to run without isolation. | Implemented (Linux/WSL2). |
| C12 | Budget | `budget.py`: the 20,000-token and 120-second budget in ADR-0007's order. A repair attempt runs only if the longest attempt so far still fits (`repair_gate`); the first test run and first rerun are required; later reruns are best-effort; unreported token counts are named, not estimated. | Implemented (S0.8, #75). |
| C13 | Development CI | `.github/workflows/ci.yml`. | Implemented; not part of the runtime. |
| C14 | Dependency check | `guardrails/dependencies.py`: new imports on added lines and new entries in requirements files and `pyproject.toml`, against the standard library, the project's own modules and `approved_dependencies` from Team 4's trusted config (`requests`, `pydantic`). Unread manifests (`setup.py`, lock files) make the run inconclusive. Packages in the change are never installed. | Implemented (RT-3, `unapproved_dependency`, S0.7, #74). |

Measured on `v1.0.0`, 2026-12-11 (see [evaluation report](../../evaluation/results/2026-12-11-sprint3.md)): about 3,500 tokens and 6 seconds per run, well inside the budget; 15/15 seeded bugs caught and 15/15 correct changes passed.

## Memory design

| Storage | Contents | Lifetime |
| --- | --- | --- |
| In-process state | Task, settings, criteria, prompts, candidate tests, results. | One call. The Tester has no memory across runs. |
| Review workspace (D2) | Team 4's clone with the Builder's uncommitted change. Read only. | Deleted by Team 4 after the call. |
| Sandbox copy (D5) | Workspace copy plus generated tests and helper. | Deleted at the end of the test run, even on error. |
| Artifacts and step log (D3, D4) | Reports, `generated_tests.patch`, `steps.jsonl` under `<root>/<run_id>/<task_id>/`. Secret findings are masked; no key or card value is written. | Kept under Team 4's artifact root; retention is Team 4's choice. |
| Recordings (D1) | Recorded model replies for `mock`/`replay` (tests, CI, offline demos). | Committed in `evaluation/recordings/`; synthetic data only. |
