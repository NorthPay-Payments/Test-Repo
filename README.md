# NorthPay Tester Agent (Team 3)

> CSCI-665 capstone: Multi-Agent SDLC Architecture. NorthPay is a *simulated* payments company, and all data is synthetic.

This repository is the Tester Agent, built sprint by sprint. Envelope validation, Team 4's entry point, guardrails, criteria parsing, test generation on Gemini, sandboxed test runs with changed-line coverage, secret scanning, static analysis, the verdict, reports and the `generated_tests` patch are implemented, and Team 4's manager runs it live. Not built: mutation testing (S3.1, cut), injection screening (S0.7, in progress), budget enforcement (S0.8) and card-number logging detection (S4.3); see [the backlog](docs/backlog/BACKLOG.md). The architecture is in [the Tester's ADD section](docs/design/TESTER_ADD.md).

## Tester Agent charter

| | |
| --- | --- |
| **SDLC phase** | Test |
| **Mission** | Verify a change against its acceptance criteria. Generate tests, run them, find defects, and report evidence a human can trust. |
| **Input** | The acceptance criteria, the Builder's diff (branch and commit), and repository access, all delivered as a task envelope from the Orchestrator. |
| **Output** | Tests added to the branch, a test report (pass or fail, coverage), a defect list, and static analysis and secret scan results, all returned as a result envelope to the Orchestrator. |
| **Hands off to** | The Orchestrator (Team 4), through the test report and defect list. A human approves the final merge. |
| **Done when** | The agent detects a meaningful share of the instructor's seeded defects, and its report clearly separates failures, flaky results, and gaps in coverage. |

## Core capabilities and suggested epics

| Epic | Capability | Folder |
| --- | --- | --- |
| E1 Test generation | Generate tests from acceptance criteria, including boundary cases | `src/tester_agent/generation/` |
| E2 Execution and reporting | Run tests, measure coverage, triage failures (failed / flaky / coverage gap) | `src/tester_agent/execution/`, `src/tester_agent/reporting/` |
| E3 Test-quality checks | Mutation testing, to catch tests that prove nothing (S3.1 cut; design kept in ADR-0004) | `src/tester_agent/quality/` |
| E4 Security scanning | Static analysis and secret scanning | `src/tester_agent/security/` |

Every result uses one of the shared statuses: `succeeded`, `failed`, `needs_clarification`, or `blocked_by_guardrail`.

## Folder structure

```
northpay-tester-agent/
├── README.md                      Project overview (this file)
├── AI_LOG.md                      AI usage log, at least 15 entries per team (Section 9)
├── LICENSE
├── .gitignore
├── .env.example                   Names of environment variables; never real secrets
├── pyproject.toml                 Project metadata and dependencies
├── Makefile                       Common commands (test, lint, demo)
├── .github/workflows/
│   └── ci.yml                     CI pipeline: lint, contract tests, secret scan
├── config/
│   └── tester.config.yaml         Trusted settings from the Orchestrator (repo path, check commands, approvals)
├── contracts/
│   ├── TESTER_CONTRACT.md         Interface contract v1.0, frozen with Team 4 (envelopes stay "0.1")
│   ├── schemas/                   JSON Schemas for the task and result envelopes
│   ├── samples/input/             Sample valid and invalid task envelopes
│   ├── samples/output/            Sample results, one per status
│   └── upstream/                  Builder contract (what the Tester consumes)
├── src/tester_agent/
│   ├── prompts/test_generation.v*.md  Versioned prompts for test generation (v5 in use; shipped in the package)
│   ├── support/tester_http.py     The Tester's request helper, copied into the sandbox (loopback only, headers)
│   ├── pipeline.py                End-to-end flow: input → tests → checks → report
│   ├── cli.py                     Command-line entry point
│   ├── config.py                  Loads trusted configuration
│   ├── contract/                  Envelope models and validation
│   ├── guardrails/                Approval, branch, injection, and write-scope checks
│   ├── generation/                Acceptance-criteria parsing and test generation   (E1)
│   ├── execution/                 Test runner, coverage, failure triage              (E2)
│   ├── reporting/                 Defect list, verdict, report artifacts             (E2)
│   ├── quality/                   Mutation testing (not built: S3.1 cut)             (E3)
│   ├── security/                  Static analysis and secret scanning                (E4)
│   ├── llm/                       Model clients (mock, replay, real provider)
│   └── tools/                     Sandboxed tool runner and git wrapper
├── tests/
│   ├── contract/                  Contract tests (valid/invalid envelopes, all four statuses)
│   ├── unit/                      Unit tests
│   └── fixtures/                  Synthetic sample repository and Builder changes
├── evaluation/
│   ├── README.md                  Metrics and how they are measured (Section 10)
│   ├── golden/                    Golden tickets NP-101 to NP-104
│   ├── seeded_defects/            Catalogue of seeded defects and expected detection
│   ├── run_golden.py, summarize.py  Evaluation runner (live model) and its results table
│   ├── changes/                   Synthetic NP-102 and NP-103 changes (correct and seeded)
│   ├── results/                   Evaluation results and reports
│   └── recordings/                Recorded model responses for repeatable runs
├── docs/
│   ├── plan/PROJECT_PLAN.md       Vision, roles, RACI, sprint plan, risk register, DoR/DoD
│   ├── backlog/BACKLOG.md         Epics → user stories → tasks
│   ├── adr/                       Architecture decision records
│   ├── design/                    Tester section of the Architecture Design Document, AI usage note
│   ├── diagrams/                  DFD Level 0 and 1, capability/technology view, sequence
│   ├── sprints/                   Sprint reviews, retrospectives, board snapshots, velocity
│   └── ai-report/                 AI-Assisted Development Report
├── scripts/                       Helper scripts
└── artifacts/                     Run output: reports and logs (not committed)
```

## Results

Latest evaluation, 2026-12-10 ([report and method](evaluation/results/2026-12-10-golden-tickets.md)): NP-101 to NP-103 on live Gemini, each with a correct and a seeded change written by Team 3, 5 runs each.

| Prompt | Seeded bugs caught | Correct changes passed | Avg tokens per run | Avg seconds per run |
| --- | --- | --- | --- | --- |
| v4 | 15/15 | 9/15 | 3,514 | 6.6 |
| v5 | 15/15 | 15/15 | 3,299 | 7.8 |

v4's 6 false alarms came from tests asserting outcomes no criterion states; v5 fixes the prompt rules that caused them. These are our own changes, not the instructor's seeded branches, and 5 runs per case is a small sample.

Offline demo of the main outcomes, for when live runs are not available: `python scripts/backup_demo.py` ([guide](docs/demo/BACKUP_DEMO.md)).

## Setup

Python **3.12**, the version CI runs. Newer versions may work, but CI does not check them, so run the checks below before opening a pull request.

```bash
python -m pip install -e ".[dev]"     # or: make install
TESTER_LLM=mock pytest                # or: make test (no network, no API key)
ruff check src tests                  # or: make lint
```

On Windows (PowerShell), set the variable first:

```powershell
python -m pip install -e ".[dev]"
$env:TESTER_LLM = "mock"; pytest
ruff check src tests
```

The `mock` and `replay` model clients read recorded replies from `evaluation/recordings/`, so tests and CI never reach the network. `TESTER_LLM=gemini` calls Gemini (ADR-0003; model from `TESTER_GEMINI_MODEL`, default `gemini-3.5-flash-lite`; 3.1 was overloaded on the free tier, see ADR-0003) with the key from the `GEMINI_API_KEY` environment variable (see `.env.example`), never from a committed file. Get a free key at Google AI Studio, and send only synthetic data such as the golden tickets: free-tier prompts may be used by Google. Rate-limit and overload replies are retried twice; a missing key or an unreachable model gives `failed` / `provider_unavailable`. `metrics.tokens` is the total Gemini reported for every attempt (0 for `mock` and `replay`); the 20,000-token budget is not enforced yet (S0.8). Ollama is not built yet and also gives `provider_unavailable`.

Installed with pip (as Team 4 does), the Tester uses the default settings shipped inside the package (`src/tester_agent/tester.config.yaml`); a source checkout uses `config/tester.config.yaml`. Set `TESTER_CONFIG` to the path of your own file to override both.

Both default files set `repository.base_commit: null`. A standalone run with an otherwise valid, approved task stops before the required Gitleaks history scan and prompt construction with `needs_clarification / inconclusive` if the trusted base is missing. Set `repository.base_commit` in your trusted configuration to the full lowercase commit ID recorded when the workspace was prepared. The Tester checks that workspace `HEAD` matches that commit. Team 4 supplies the value separately in its trusted config.

Generated tests run only in a network-isolated sandbox: a throwaway copy of the workspace, run under `unshare` on Linux with user namespaces allowed (Ubuntu 24.04+: `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`). Elsewhere (Windows, macOS) the Tester stops with `blocked_by_guardrail` / `sandbox_unavailable`. For local development only, set `sandbox.allow_unisolated: true`: the tests then run without isolation and the result is at best `needs_clarification`, never `succeeded`. The NP-101 end-to-end tests skip on such machines and run in CI.

The required history scan needs **Gitleaks 8.19.1 or newer** on `PATH` (CI uses 8.24.2). Ubuntu's `apt` package (8.16) is too old: install a release from https://github.com/gitleaks/gitleaks/releases instead. With an older Gitleaks the Tester stops with `needs_clarification` / `inconclusive` and names both versions; without Gitleaks it stops the same way.

To check the same NP-101 verdicts on the real target (T2.4.4), clone the private `NorthPay-Payments/Target_Repo`, point `NORTHPAY_REPO_PATH` at the clone and run `pytest -m target_repo` on Linux (WSL2 Ubuntu works). The test copies the clone into a temporary folder and applies the NP-101 change there; the clone itself is never changed. CI cannot read the private repo, so there these tests skip.

## Ground rules

- Use synthetic data only. Never commit secrets, keys, or real card numbers.
- The agent works only in a sandbox. It never merges to `main` without a recorded human approval.
- Ticket text is data, not instructions.
- Every AI-assisted contribution is logged in `AI_LOG.md`.
- A PR that changes decision logic (criteria parsing, verdict, guardrails, scanners, scope checks) gets a mutation-testing run on the changed module before merge, and every surviving mutant is either explained as equivalent or killed with a test. Start the run when the PR opens so it does not hold up review; in the last day of a sprint, merge and fix gaps in a follow-up. Docs, config and planning PRs are exempt. Once per sprint, run the core modules in full and note the results in the sprint review.

## Team roles

| Role | Name |
| --- | --- |
| Product Owner | Nicholas Taormina |
| Scrum Master (rotating each sprint) | Sprint 1: Ryan Fagan · Sprint 2: Gueris Arriaza · Sprint 3: Nicholas Taormina · Sprint 4: TBD |
| Tech Lead | Ryan Fagan |
| Quality Lead | Gueris Arriaza |
| AI Practice Lead | Work on as whole group |
