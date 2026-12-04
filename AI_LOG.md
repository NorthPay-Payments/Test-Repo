AI usage log.

Template:

| Field                            | Your entry (example from a Track A student)|
|------------                      |-----|
| Entry # / date                   |   4 / Oct 21, 7:40 pm  |
| Tool, model, mode                | GitHub Copilot, agent mode (auto model)|
| Slice                            | Slice 3: domain rule validate_schedule()|
| Development stage                | Building the agent |
| Prompt (verbatim or summarized)  | Pasted the contract and three boundary examples (44, 45, 46 minutes) from requirements.md. Asked for the function and tests only, no new dependencies, only files in /src/orders.  |
| What the AI produced     | The function and four tests. It called datetime.now() directly and also added a helper module I did not request. |
| What I verified | Ran pytest (all passed, but tests used the real clock). Read the full diff. Mutation check: changed 45 to 44 in the rule and a test failed, as expected. |
| What I changed and why | Injected a clock parameter so tests are deterministic. Deleted the unrequested helper module (scope creep).|
| Outcome | Modified, then accepted. Committed as “Add 45-minute lead-time rule (AI-assisted, clock injected)”.|

*** Start of Entries ***

| Field | Nicholas Taormina |
|---|---|
| Entry # / date | 1 / Dec 4, 2026, 4:45 pm |
| Tool, model, mode | Claude (Opus 5.5), chat assistant with code workspace |
| Slice | E0.6 – Initialize Team Repository |
| Development stage | Project initialization and architecture |
| Prompt (verbatim or summarized) | Attached the capstone assignment PDF and the Builder Agent Interface Contract V0.1. "NorthPay Payments is a mid-sized fictional payments management system. Generate an initial repository, README file, and folder structure for the test agent. Follow the Test Agent's mission, inputs, outputs, and core capabilities specified in the capstone assignment." |
| What the AI produced | A full working Tester Agent scaffold: draft Tester Contract V0.1, JSON schemas and samples, Python source (test generation, pytest/coverage runner, flaky triage, mutation testing, Bandit and secret scanning, guardrails), a synthetic demo sandbox with a seeded defect, 119 tests, CI pipeline, README, plan, backlog, ADRs, and diagrams. |
| What I verified | Reviewed the delivered zip and README against the Tester Agent charter in the assignment. |
| What I changed and why | Did not use it. As Product Owner I only wanted the folder and file structure, not generated code. |
| Outcome | Rejected. Replaced by entry 2. |

---


| Field | Nicholas Taormina |
|---|---|
| Entry # / date | 2 / Dec 4, 2026, 5:05 pm |
| Tool, model, mode | Claude (Opus 5.5), chat assistant with code workspace |
| Slice | E0.6 – Initialize Team Repository |
| Development stage | Project initialization and architecture |
| Prompt (verbatim or summarized) | "I do not want any code generated in the files, just the file schema alone, as I am the product owner." |
| What the AI produced | A repository skeleton: a README with the Tester Agent's mission, inputs, outputs, done criteria, epics E1–E4, an annotated folder tree, ground rules, and a team-roles table, plus 60 empty placeholder files and folders (contracts, config, src modules per epic, tests, evaluation, docs). |
| What I verified | Checked that every file except the README is empty and that the folder structure matches the Tester Agent's capabilities in the assignment. |
| What I changed and why | Nothing. |
| Outcome | Accepted. Committed and pushed to the Test-Repo GitHub repository. |

---


| Field | Nicholas Taormina |
|---|---|
| Entry # / date | 3 / Dec 4, 2026, 6:11 pm |
| Tool, model, mode | Claude (Opus 5.5), chat assistant with code workspace |
| Slice | AI usage log |
| Development stage | Documentation |
| Prompt (verbatim or summarized) | Attached the team's existing AI usage log. "Structure my AI_LOG just like this one." |
| What the AI produced | This AI_LOG.md in the team's table format, with entries 1–3 for my work so far, and instructions for adding Markdown tables on GitHub. |
| What I verified | Previewed the file on GitHub to confirm the tables render. |
| What I changed and why | |
| Outcome | |

---


| Field | Ryan Fagan |
|---|---|
| Entry # / date | 4 / Dec 4, 2026 |
| Tool, model, mode | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| Slice | Sprint 0 – Tools and environments |
| Development stage | Project initialization (environment and dependencies) |
| Prompt (verbatim or summarized) | "read pdf. we're on test team. set up env and dependencies" (with the capstone brief PDF attached) |
| What the AI produced | Found that `.venv` (Python 3.14) already had the core and dev dependencies. Read Team 1's repo and found that its NorthPay Sandbox API stand-in needs FastAPI. Added a `sandbox` extra (`fastapi`, `httpx`, `uvicorn`) to `pyproject.toml` and excluded `tests/fixtures/` from Ruff. Filled `.env.example` (variable names only), the `Makefile` (install, lint, test, contract, cov, scan, clean) and `.github/workflows/ci.yml` (install, Ruff, pytest with coverage, Bandit, gitleaks CLI; adapted from Team 1's pipeline). |
| What I verified | `pip install -e ".[dev,sandbox]"` succeeded when I re-ran it in my terminal. All packages import, and every tool reports its version. The Sandbox API's own test (`test_create_payment`) passes in our venv. `pytest` fails at `tests/conftest.py`, which is expected while `src/tester_agent/*` is still empty. |
| What I changed and why | The AI first enabled stricter Ruff rules (`E, F, I, B, UP`), which flagged 16 long-line errors in existing tests, so it reverted to Ruff's defaults to avoid adding failures. It did not add `mutmut` (ADR-0004 chose a built-in mutator) or an LLM SDK (ADR-0003 was still pending). |
| Outcome | Accepted (with the Ruff rule change reverted). |

---


| Field | Ryan Fagan |
|---|---|
| Entry # / date | 5 / Dec 4, 2026 |
| Tool, model, mode | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| Slice | Sprint 0 – Tools and environments; ADR-0003 |
| Development stage | Project initialization; Design and architecture |
| Prompt (verbatim or summarized) | The follow-ups from entry 4: "install gitleaks locally (`winget install gitleaks`); fix the 3 pre-existing Ruff findings in `demo.py` and `test_result_schema.py`; decide ADR-0003." |
| What the AI produced | Installed gitleaks 8.30.1 with winget. Fixed 3 Ruff findings without changing behaviour: wrapped a two-line acceptance criterion in parentheses in `demo.py` (ISC004), replaced an unused `noqa` with a plain comment in `demo.py` (RUF100), and added `check=False` in `test_result_schema.py` (PLW1510). For ADR-0003 it offered three options instead of deciding. After I chose, it rewrote `docs/adr/0003-model-provider.md`: Gemini free tier (`gemini-3.1-flash-lite`) as the default, Ollama (`qwen2.5:7b`) as the fallback, `mock` for tests and CI, and `replay` for evaluations, citing Team 1's ADR 0011 measurements as context. |
| What I verified | `ruff check src tests` passes. `gitleaks git --redact .` found no leaks. ADR-0003's variable names match `.env.example`. The quoted Team 1 figures (15/15 vs 14/15, 4.41 vs 3.46, ~6 s vs 1.5–5 min) match their ADR 0011. |
| What I changed and why | The provider decision was mine: I chose Gemini + Ollama to match Team 1. Their numbers measure planning, not test generation, so the ADR labels them as context only and leaves our own columns as "measure in Sprint 2". |
| Outcome | Accepted. Follow-up: measure Gemini vs Ollama on NP-101 to NP-103 in Sprint 2, and put a Gemini key in `.env` (never commit it). |
