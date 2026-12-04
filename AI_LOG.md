# AI Usage Log: Team 3 (Tester Agent)

Every AI-assisted contribution is logged here (capstone brief, Section 9). Target: at least 15 entries spread across the sprints. Each entry names the student who wrote it.

**Outcome values:** Accepted · Modified · Rejected

---

## Entry 1: Development environment and dependency setup

| Field | Detail |
| --- | --- |
| **Date** | 2026-12-04 |
| **Student** | Ryan Fagan |
| **Tool and mode** | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| **Sprint / stage** | Sprint 0 (Inception) · Tools and environments |
| **Prompt** | "read pdf. we're on test team. set up env and dependencies" (with the capstone brief PDF attached) |

**What the AI produced**
- Inspected the repo and found that `.venv` (Python 3.14) already had the core and dev dependencies installed.
- Read Team 1's repo and found that it contains the NorthPay Sandbox API, a stand-in for the target system, which needs FastAPI.
- `pyproject.toml`: added a `sandbox` optional extra (`fastapi`, `httpx`, `uvicorn`) and excluded `tests/fixtures/` from Ruff.
- Filled `.env.example` with variable names only (`TESTER_LLM`, Gemini and Ollama settings, `NORTHPAY_REPO_PATH`).
- Filled `Makefile` with targets `install`, `lint`, `test`, `contract`, `cov`, `scan` and `clean`.
- Filled `.github/workflows/ci.yml` with steps: install, Ruff, pytest with coverage, Bandit, and the gitleaks CLI (adapted from Team 1's pipeline).

**What I verified**
- `pip install -e ".[dev,sandbox]"` succeeded (re-run by me in the terminal; all requirements satisfied).
- All packages import, and pytest, ruff, bandit, detect-secrets and coverage report their versions.
- The NorthPay Sandbox API's own test (`test_create_payment`) passes using our venv.
- `pytest` still fails at `tests/conftest.py`. This is expected, because `src/tester_agent/*` is still an empty placeholder.

**What I changed and why**
- The AI first enabled stricter Ruff rules (`E, F, I, B, UP`), which flagged 16 long-line errors in existing tests. It reverted to Ruff's defaults so the setup would not introduce new failures.
- The AI did **not** add `mutmut`, because ADR-0004 chose a built-in mutator. It did not add an LLM SDK, because ADR-0003's provider decision is still pending.

**Outcome:** Accepted (with the Ruff rule change reverted)

**Follow-ups:** install gitleaks locally (`winget install gitleaks`); fix the 3 pre-existing Ruff findings in `demo.py` and `test_result_schema.py`; decide ADR-0003.

---

## Entry 2: Setup follow-ups (gitleaks, Ruff fixes, ADR-0003)

| Field | Detail |
| --- | --- |
| **Date** | 2026-12-04 |
| **Student** | Ryan Fagan |
| **Tool and mode** | Claude Code (Claude Opus 5.5), VS Code extension, agent mode |
| **Sprint / stage** | Sprint 0 (Inception) · Tools and environments; Design and architecture (ADR) |
| **Prompt** | The three follow-ups from Entry 1, pasted as the request: "install gitleaks locally (`winget install gitleaks`); fix the 3 pre-existing Ruff findings in `demo.py` and `test_result_schema.py`; decide ADR-0003." |

**What the AI produced**
- Installed gitleaks 8.30.1 with `winget` (the installer hash was verified by winget).
- Fixed 3 Ruff findings without changing behaviour:
  - `src/tester_agent/demo.py`: wrapped a two-line acceptance criterion in parentheses (ISC004), so the implicit string concatenation is explicit and not a missing comma.
  - `src/tester_agent/demo.py`: replaced an unused `# noqa: S603` with a plain comment that keeps the rationale (RUF100).
  - `tests/contract/test_result_schema.py`: added `check=False` to `subprocess.run` (PLW1510), because the test asserts on `returncode` itself.
- Asked me which provider to choose for ADR-0003 rather than deciding alone. It offered three options: Gemini + Ollama, Ollama only, or leave it pending.
- After I chose **Gemini + Ollama**, it rewrote `docs/adr/0003-model-provider.md`:
  - Status Accepted.
  - Gemini free tier (`gemini-3.1-flash-lite`) as the default.
  - Ollama (`qwen2.5:7b`) as the fallback.
  - `mock` for tests and CI, and `replay` for evaluations.
  - Team 1's ADR 0011 measurements cited as context.

**What I verified**
- `ruff check src tests` reports "All checks passed!"
- `gitleaks version` reports 8.30.1, and `gitleaks git --redact .` scanned 1 commit and found no leaks.
- ADR-0003's variable names (`TESTER_LLM`, `TESTER_GEMINI_MODEL`, `TESTER_OLLAMA_MODEL`, `GEMINI_API_KEY`) match `.env.example`.
- The figures quoted from Team 1 (15/15 vs 14/15, 4.41 ± 0.14 vs 3.46 ± 0.97, ~6 s vs 1.5–5 min) match their ADR 0011.

**What I changed and why**
- The decision is ours, not the AI's. It proposed options with a recommendation, and I chose one.
- Team 1's numbers measure *planning*, not *test generation*. So our ADR labels them as context only, and our own quality and latency columns stay "measure in Sprint 2" instead of borrowing their results.

**Outcome:** Accepted

**Follow-ups:** measure Gemini vs Ollama on NP-101 to NP-103 for test generation in Sprint 2 and fill in ADR-0003's table; get a Gemini key from Google AI Studio and put it in `.env` (never commit it).

---
