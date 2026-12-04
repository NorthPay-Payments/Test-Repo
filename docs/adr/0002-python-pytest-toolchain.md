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
