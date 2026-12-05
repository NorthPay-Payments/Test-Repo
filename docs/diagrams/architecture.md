# Architecture: capabilities and technologies

**Status: draft (S6.1, Sprint 1).** Each capability of the Tester beside the technology chosen for it, and the decision that chose it.

## Capability view

```mermaid
flowchart TB
    subgraph IN["Entry points"]
        A1["Team 4 call<br/>adapter.run(task, repo_path, config)"]
        A2["Standalone CLI<br/>tester-agent validate / run"]
    end
    subgraph CORE["Tester pipeline (pipeline.py)"]
        C1["Contract validation"]
        C2["Trusted configuration"]
        C3["Guardrails"]
        C4["Test generation"]
        C5["Test execution and coverage"]
        C6["Security scanning"]
        C7["Test-quality check (mutation)"]
        C8["Verdict and reporting"]
        C9["Step logging"]
    end
    subgraph EXT["Outside the Tester"]
        E1["Model provider"]
        E2["Review workspace (git)"]
        E3["Artifacts store"]
    end
    A1 -->|"task envelope, config"| C1
    A2 -->|"task envelope"| C1
    C1 -->|"validated task"| C3
    C3 -->|"criteria, write scope"| C4
    C4 -->|"prompt"| E1
    E1 -->|"generated test source"| C4
    C4 -->|"generated test files"| E2
    E2 -->|"source, tests, diff"| C5
    E2 -->|"changed files, commits"| C6
    C5 -->|"baseline green?"| C7
    E2 -->|"changed source lines"| C7
    C3 -->|"block reason"| C8
    C5 -->|"test results, coverage"| C8
    C6 -->|"masked findings"| C8
    C7 -->|"mutants killed / survived"| C8
    C2 -.->|"approval, settings"| C3
    C2 -.->|"check settings"| C5
    C2 -.->|"mutation on/off"| C7
    C2 -.->|"artifacts_dir"| C8
    C8 -->|"reports, generated_tests patch"| E3
    CORE -.->|"one step line per stage"| C9
```

## Technology view

| Capability | Technology | Decision |
| --- | --- | --- |
| Entry point for Team 4 | Plain Python function `run(task, repo_path, config) -> dict` | ADR-0006 (Team 4's orchestrator calls agents as functions) |
| Standalone entry point | `argparse` CLI (`tester-agent`) | S0.1 |
| Contract validation | Pydantic v2 strict models; JSON Schema generated from them (`scripts/export_schemas.py`) | ADR-0006 |
| Trusted configuration | YAML (`pyyaml`) validated by Pydantic; overrides from environment variables; secrets from `.env` (`python-dotenv`) only | S0.4, ADR-0003 |
| Guardrails | Own code: approval, branch, commit and write-scope checks; path checks that resolve symlinks | S0.6, S2.1, S0.7 |
| Test generation | `LLMClient` interface: Gemini free tier (`gemini-3.1-flash-lite`) by default, Ollama (`qwen2.5:7b`) offline, `mock` for tests and CI, `replay` for evaluations | ADR-0003 |
| Generated-code safety | Python `ast`: parse check, import allow-list, no `eval` / `exec` / dynamic imports | S1.2 |
| Test execution | pytest (also runs the target repo's `unittest` tests), JUnit XML for per-test results | ADR-0002 |
| Changed-line coverage | coverage.py JSON (`pytest-cov`) plus our own diff parser | ADR-0002, S2.2 |
| Sandboxed tool runs | `subprocess` without a shell, with timeouts and a command allow-list from config; git wrapper with no commit, merge or push | S2.2 |
| Static analysis | Bandit (JSON output), blocking Medium/High only on added lines | S4.2 |
| Secret scanning | gitleaks over `base..head`, plus our own Luhn card-number check with masking | S4.1, ADR-0007 |
| Test-quality check | Built-in changed-line mutator (operator flips, constants later) | ADR-0004, S3.1 |
| Verdict and reporting | Own rules; verdict folded into the shared status; JSON report artifacts | ADR-0005, S2.3 |
| Budget | Required checks first, best-effort checks skipped first; measured tokens and seconds | ADR-0007, S0.8 |
| Step logging | JSONL, one line per step with `run_id` and `task_id` | S0.5 |
| Development checks | Ruff, Bandit and gitleaks in GitHub Actions CI | ADR-0002 |

Language and runtime: Python 3 (ADR-0002). The target, Team 4's Target_Repo, is a standard-library `http.server` app with `unittest` tests.
