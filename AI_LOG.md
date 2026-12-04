# AI Usage Log: Team 3 (Tester Agent)

This log records every use of an AI tool on the project, as the CSCI-665 capstone brief requires (Section 9). It feeds the AI-Assisted Development Report.

---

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

---


| Field | Ryan Fagan |
|---|---|
| Entry # / date | 6 / Dec 4, 2026 |
| Tool, model, mode | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| Slice | Sprint 0 – Product backlog (`docs/backlog/BACKLOG.md`) |
| Development stage | Project planning |
| Prompt (verbatim or summarized) | "what next? do we need EARS criteria stories?", then "yes" to drafting the backlog with EARS stories for Sprints 1–2 as a PR for the Product Owner to review. |
| What the AI produced | A draft backlog: vision, epics E0–E5 with goals and success measures, 15 user stories for Sprints 1–2 in "As a… I want… so that…" form with EARS acceptance criteria and proposed points, tasks under each story that name the existing tests they must pass, later-sprint items L1–L7, and 3 open questions for the PO. |
| What I verified | Cross-checked every test name in the backlog against `tests/`. All exist, and all 72 agent tests are mapped to a story. Criteria wording checked against the brief (§7.2, §7.3, §7.5, Appendix A) and ADR-0004/0005. |
| What I changed and why | Marked as a DRAFT: points are proposals for planning poker, task owners are blank, and the PO (Nicholas) owns priorities. Flagged that Sprint 2 at 41 pts is likely over capacity, with a suggested cut. |
| Outcome | Pending PO review (submitted as a pull request). |

---


| Field | Ryan Fagan |
|---|---|
| Entry # / date | 7 / Dec 4, 2026 |
| Tool, model, mode | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| Slice | Sprint 0 – Product backlog (`docs/backlog/BACKLOG.md`) |
| Development stage | Project planning |
| Prompt (verbatim or summarized) | "remove the weeks timeline" |
| What the AI produced | Removed the week references from the backlog: the "Sprint dates follow brief §7.3" line, "(weeks 6–7)" and "(weeks 8–9)" from the sprint headings, and "the Week 12 milestone" in story S2.4 (now "the prototype milestone demo"). Committed and pushed to `docs/backlog-draft`. |
| What I verified | Searched the backlog for "week" afterwards: no matches. Sprint numbers and all stories are unchanged. |
| What I changed and why | Nothing beyond the request. Dates belong in the project plan, which the team will align to our own calendar, so the backlog stays organised by sprint only. |
| Outcome | Accepted. |

---


| Field | Ryan Fagan |
|---|---|
| Entry # / date | 8 / Dec 4, 2026 |
| Tool, model, mode | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| Slice | Sprint 0 – CI pipeline (`.github/workflows/ci.yml`) |
| Development stage | Tools and environments; security |
| Prompt (verbatim or summarized) | Shared the GitHub email "Run failed: tester-ci - docs/backlog-draft". |
| What the AI produced | Read the run through the GitHub API. Install and Ruff passed, pytest failed with exit code 4 (`conftest.py` cannot import from the still-empty `config.py`), and **Bandit and gitleaks were skipped** because an earlier step failed. Changed CI so both security steps run even when tests fail (`if: !cancelled()`; Bandit only if install succeeded). Updated `actions/checkout` and `actions/setup-python` from v4/v5 to v7 (Node 24) to clear the Node 20 deprecation warning. |
| What I verified | Ran Bandit and gitleaks locally before pushing. gitleaks found no leaks. Bandit failed on 2 low-severity findings in `demo.py` (B404 importing subprocess, B603 calling it), so the new step would have gone red. Checked that v7 of both actions declares `node24`. The workflow YAML parses. |
| What I changed and why | Marked the 2 Bandit findings `# nosec` with a reason on the line above, because the agent must run real tools (brief §5) and the call uses a fixed command with no shell. Suppressing those 2 lines is narrower than raising Bandit's severity threshold for all code. The AI's first attempt put each reason after `nosec`, which Bandit misread as test IDs, and a comment inside the import block, which Ruff rejected (I001); both fixed. pytest stays red on purpose until S0.4 and S0.1 are built, so the failure isn't hidden. |
| Outcome | Modified, then accepted. |
