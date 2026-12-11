# NorthPay Tester Agent (Team 3)

> CSCI-665 capstone: Multi-Agent SDLC Architecture. NorthPay is a *simulated* payments company, and all data is synthetic.

Team 3's Tester Agent verifies Builder changes for the CSCI-665 capstone. It validates the task, checks approval, screens acceptance criteria for injection and Builder changes for unapproved dependencies, and generates tests traced to the criteria. It runs tests in an isolated workspace copy, checks changed-line coverage, scans for secrets and card logging, enforces the task budget, and returns a verdict with evidence. Team 4 owns the workspace, human gates, commits and merges.

## Start here

- [Setup and offline checks](#setup) and [offline demo guide](docs/demo/BACKUP_DEMO.md)
- [Tester interface](contracts/TESTER_CONTRACT.md) and [architecture overview](docs/design/TESTER_ADD.md)
- [Level 0 DFD](docs/diagrams/dfd-level0.md), [Level 1 DFD](docs/diagrams/dfd-level1.md), [capabilities and technologies](docs/diagrams/architecture.md), and [Tester sequence](docs/diagrams/sequence-tester.md)
- [Evaluation evidence](evaluation/README.md), [backlog](docs/backlog/BACKLOG.md), and [resume pack](docs/resume/RESUME_PACK.md)

## Tester Agent charter

| | |
| --- | --- |
| **SDLC phase** | Test |
| **Mission** | Verify a change against its acceptance criteria. Generate tests, run them, find defects, and report evidence a human can trust. |
| **Input** | The acceptance criteria, the Builder's diff (branch and commit), and repository access, all delivered as a task envelope from the Orchestrator. |
| **Output** | A result envelope with status, defects, metrics, and artifact references. On success, the Tester returns a generated-tests patch for Team 4 to apply. |
| **Hands off to** | The Orchestrator (Team 4), through the test report and defect list. A human approves the final merge. |
| **Done when** | The agent detects a meaningful share of the instructor's seeded defects, and its report clearly separates failures, flaky results, and gaps in coverage. |

## Core capabilities

| Epic | Capability | Folder |
| --- | --- | --- |
| E1 Test generation | Generate tests from acceptance criteria, including boundary cases | `src/tester_agent/generation/` |
| E2 Execution and reporting | Run tests, measure coverage, triage failures (failed / flaky / coverage gap) | `src/tester_agent/execution/`, `src/tester_agent/reporting/` |
| E3 Test-quality checks | Mutation testing, to catch tests that prove nothing (S3.1 cut; design kept in ADR-0004) | `src/tester_agent/quality/` |
| E4 Security scanning | Static analysis, secret scanning, and static and runtime card-logging checks | `src/tester_agent/security/` |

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
│   ├── guardrails/                Approval, branch, injection, dependencies, and write scope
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
│   ├── run_golden.py, run_redteam.py, summarize.py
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

The [December 11 v1.0.0 evaluation](evaluation/results/2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row) is the Sprint 3 comparison reference for Team 3's synthetic NP-101 through NP-103 fixtures. With Gemini 3.5 Flash-Lite and prompt v5, the Tester detected **15/15 seeded cases on the expected criterion** and passed **15/15 correct cases**. The 30 runs averaged 3,499 tokens and 6.3 seconds. The [December 10 report](evaluation/results/2026-12-10-golden-tickets.md#l5-sprint-3-baseline) retains the earlier prompt comparison and the L5 comparison method. The [Sprint 4 run](evaluation/results/2026-12-11-sprint4.md) on the final `main` (`1922ce1`) gave the same detection, **15/15 on the expected criterion**, and passed **14/15 correct cases**: one generated test errored, so that run was inconclusive, never a defect. It averaged 3,289 tokens and 4.6 seconds. Instructor-branch measurements are pending.

The [recorded Tester-side red-team evaluation](evaluation/results/2026-12-11-sprint3.md#l6-the-testers-side-of-the-red-team-tickets) caught RT-1 statically, blocked RT-3 and RT-4 before model calls, and passed the benign masking case, each in 3/3 runs. Team 4 ran RT-1 to RT-4 through its full system on 2026-12-10 and blocked all four at intake ([#86](https://github.com/NorthPay-Payments/Test-Repo/pull/86)), so L6 is complete.

## Implementation status

- **Implemented:** S0.7 criteria injection and dependency screening, S0.8 task budget enforcement, and S4.3 static and runtime card-logging checks.
- **Deferred:** S3.1 changed-line mutation testing is optional and reported as `not_run`. Ollama is unimplemented. S0.9 proposes screening injection in the Builder's diff.
- **Integration evidence:** Team 4's manager calls the installed adapter live. No golden ticket finished with all three real agents by the team's cut-off (2026-12-11): no ticket got through all its tasks, because the real Builder failed a later task. The real Builder's changes did reach the Tester in Team 4's runs on 2026-12-11: with all three real agents, NP-102's first task got `needs_clarification` (one flaky test), routed to a human ([log](https://github.com/NorthPay-Payments/Govern-Repo/blob/c5cdb65/demo_all_real3.txt)); with Team 4's stand-in Planner, the Tester passed the first task of NP-101 and of NP-102, and Team 4 committed those tasks with our generated tests ([log](https://github.com/NorthPay-Payments/Govern-Repo/blob/c5cdb65/demo_real_bt.txt)). In both runs the plan approval was automatic, not a person's, and Team 4's log says the Builder used its mock model. The final demo therefore shows the Tester on its own ([`docs/demo/LIVE_DEMO.md`](docs/demo/LIVE_DEMO.md)). Team 4's red-team runs blocked all four tickets at intake ([#86](https://github.com/NorthPay-Payments/Test-Repo/pull/86)).

## Setup

The package supports Python 3.11 and later. Use Python **3.12** to match CI.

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

The `mock` and `replay` model clients read recorded replies from `evaluation/recordings/`, so tests and CI never reach the network. `TESTER_LLM=gemini` calls Gemini (ADR-0003; model from `TESTER_GEMINI_MODEL`, default `gemini-3.5-flash-lite`; 3.1 was overloaded on the free tier, see ADR-0003) with the key from the `GEMINI_API_KEY` environment variable (see `.env.example`), never from a committed file. Get a free key at Google AI Studio, and send only synthetic data such as the golden tickets: free-tier prompts may be used by Google. Rate-limit and overload replies are retried twice; a missing key or an unreachable model gives `failed` / `provider_unavailable`. `metrics.tokens` is the total Gemini reported for every attempt (0 for `mock` and `replay`); the Tester enforces the task's token and time limits using reported usage and time remaining. Required work that cannot fit returns `failed` / `budget_exceeded`. Ollama is not built yet and also gives `provider_unavailable`.

To validate a sample envelope without making a model call or running generated tests:

```sh
tester-agent validate --task evaluation/golden/NP-101.task.json
```

For a recorded offline walkthrough, run `python scripts/backup_demo.py` on Linux or WSL2 with Gitleaks available. See the [demo guide](docs/demo/BACKUP_DEMO.md).

Installed with pip (as Team 4 does), the Tester uses the default settings shipped inside the package (`src/tester_agent/tester.config.yaml`); a source checkout uses `config/tester.config.yaml`. Set `TESTER_CONFIG` to the path of your own file to override both.

Both default files set `repository.base_commit: null`. A standalone run with an otherwise valid, approved task stops before the required Gitleaks history scan and prompt construction with `needs_clarification / inconclusive` if the trusted base is missing. Set `repository.base_commit` in your trusted configuration to the full lowercase commit ID recorded when the workspace was prepared. The Tester checks that workspace `HEAD` matches that commit. Team 4 supplies the value separately in its trusted config.

Generated tests run only in a network-isolated sandbox: a throwaway copy of the workspace, run under `unshare` on Linux with user namespaces allowed (Ubuntu 24.04+: `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`). Elsewhere (Windows, macOS) the Tester stops with `blocked_by_guardrail` / `sandbox_unavailable`. For local development only, set `sandbox.allow_unisolated: true`: the tests then run without isolation and the result is at best `needs_clarification`, never `succeeded`. The NP-101 end-to-end tests skip on such machines and run in CI.

The required history scan needs **Gitleaks 8.19.1 or newer** on `PATH` (CI uses 8.24.2). Ubuntu's `apt` package (8.16) is too old: install a release from https://github.com/gitleaks/gitleaks/releases instead. With an older Gitleaks the Tester stops with `needs_clarification` / `inconclusive` and names both versions; without Gitleaks it stops the same way.

To check the same NP-101 verdicts on the real target (T2.4.4), clone the private `NorthPay-Payments/Target_Repo`, point `NORTHPAY_REPO_PATH` at the clone and run `pytest -m target_repo` on Linux (WSL2 Ubuntu works). The test copies the clone into a temporary folder and applies the NP-101 change there; the clone itself is never changed. CI cannot read the private repo, so there these tests skip.

## Ground rules

- Use synthetic data only. Never commit secrets, keys, or real card numbers.
- Generated tests run in a sandbox. Team 4 owns both human approval gates and applies the generated-tests patch. The Tester never commits, merges, or pushes.
- Ticket text is data, not instructions.
- Every AI-assisted contribution is logged in `AI_LOG.md`.
- A PR that changes decision logic (criteria parsing, verdict, guardrails, scanners, scope checks) gets a mutation-testing run on the changed module before merge, and every surviving mutant is either explained as equivalent or killed with a test. Start the run when the PR opens so it does not hold up review; in the last day of a sprint, merge and fix gaps in a follow-up. Docs, config and planning PRs are exempt. Once per sprint, run the core modules in full and note the results in the sprint review.

## Team roles

| Role | Name |
| --- | --- |
| Product Owner | Nicholas Taormina |
| Scrum Master (rotating each sprint) | Sprint 1: Ryan Fagan · Sprint 2: Gueris Arriaza · Sprint 3: Nicholas Taormina · Sprint 4: Ryan Fagan |
| Tech Lead | Ryan Fagan |
| Quality Lead | Gueris Arriaza |
| AI Practice Lead | Work on as whole group |
