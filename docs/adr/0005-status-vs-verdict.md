# ADR-0005: Run status vs. verdict, and "not run is never pass"

- **Status:** Proposed (needs Team 4 agreement)
- **Date:** 2026-12-04

## Context
The shared statuses (`succeeded`, `failed`, `needs_clarification`, `blocked_by_guardrail`) describe whether an agent did its job. For the Tester, "I found a bug" is a successful outcome. Mapping it to `failed` would make the Orchestrator retry the Tester instead of routing the defect back to the Builder.

## Options considered
1. Report defects as `status: failed`. Simple, but it conflates tool failure with product failure.
2. **Add `outputs.verdict` (pass / fail / inconclusive) next to the shared status.** The status stays agent-centric, and the verdict is change-centric.
3. Add a fifth status, `defects_found`. That changes the shared enum for every team.

## Decision
Option 2. The verdict rules are in `src/tester_agent/reporting/report.py` and the contract. A required check that did not run, errored, or produced flaky results can never yield `pass`. It yields `inconclusive`.

## Consequences
- Team 4's state machine routes on `status` first, then on `verdict` (fail → back to the Builder with the defect list; inconclusive → a human looks; pass → merge gate).
- One extra field in the Tester result schema, which needs to be in the v1.0 freeze.
