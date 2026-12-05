# ADR-0002: Python + pytest toolchain and real tools

- **Status:** Proposed
- **Date:** 2026-12-04

## Context
The Tester must call real tools (Section 5): a test runner, a coverage tool, static analysis, and a secret scanner. The NorthPay Sandbox API's language is not yet confirmed. This scaffold assumes Python.

## Options considered
1. **Python + pytest + pytest-cov + Bandit.** Mature, free, JSON/JUnit output that is easy to parse, and a team skill match.
2. **Language-agnostic runner** (shell out to whatever the sandbox's `make test` does). Flexible, but it gives weaker evidence: there is no per-test result or coverage without per-language adapters.
3. **Node/Jest.** Only sensible if the sandbox is a Node service.

## Decision
Option 1 for the agent itself, and for target repos that use Python. Check commands are **configured** (`checks.*` in trusted config), so we can add adapters if the sandbox turns out to be a different stack.

## Consequences
- JUnit XML (xunit1) gives node IDs and line numbers. `coverage.json` gives per-line data for changed-line coverage.
- pytest is pinned to the sandbox (`--rootdir`, `-c`) so a parent folder's config cannot leak in.
- Revisit this ADR once the instructor's repository is published.

## Update (2026-12-04): what Team 4's code says about the target repo
Team 4's `orchestrator.py` says the real NorthPay repo keeps its code in `app.py` and its tests in `tests/`, run with `python -m unittest discover -s tests`. It is still Python, so this decision holds: pytest discovers and runs `unittest` test cases, and pytest-cov and Bandit work the same.

Two follow-ups before this ADR is accepted:
- Get the link to the real repo from Team 4, and check that pytest collects its existing tests unchanged.
- Our fixtures (`tests/fixtures/`) are a synthetic stand-in in the real repo's layout: a standard-library `app.py` and unittest tests in `tests/`, the same shape as the private `NorthPay-Payments/Target_Repo`. Run under pytest with `python -m pytest`, so the repo root is importable (the tests `import app`).
