# ADR-0005: Fold the Tester's verdict into the shared status, and "not run is never pass"

- **Status:** Accepted (Sprint 0). Revised on 2026-12-04: the first draft chose option 2; this version chooses option 1 after reading Team 4's code.
- **Date:** 2026-12-04

## Context
The shared statuses (`succeeded`, `failed`, `needs_clarification`, `blocked_by_guardrail`) describe whether an agent did its job. For the Tester, "I found a bug" is a successful outcome, so a separate verdict (pass / fail / inconclusive) seemed cleaner.

Team 4's `orchestrator.py` (Govern-Repo) already decides how a Tester result is routed, **on `status` only**:
- `succeeded` → the merge approval gate.
- anything else → retry the Builder, passing `outputs.defects` as `repair_context`.

Team 4's `validate_result` also accepts **exactly** `tests_run`, `defects` and `summary` in the Tester's `outputs`, so an extra `verdict` field is rejected as a protocol error.

## Options considered
1. **Fold the verdict into `status`.** pass → `succeeded`, fail → `failed` (first error `defects_found`), inconclusive → `needs_clarification` (first error `inconclusive`). Works with Team 4's code today. It mixes "the change is bad" with "the Tester broke", which the `defects_found` error code separates.
2. **Add `outputs.verdict` next to `status`** (the first draft). Cleaner, but Team 4 would have to change `OUTPUT_DEFAULTS`, `validate_result` and their routing. Until they did, a `succeeded` + `verdict: fail` result would be sent to the **merge** gate, which is unsafe.
3. **Add a fifth status, `defects_found`.** Changes the shared enum for all four teams.

## Decision
Option 1. The verdict stays as an internal concept (`decide_verdict` in `src/tester_agent/reporting/report.py`) and is mapped to the status by `status_for_verdict`. A required check that did not run, errored or gave flaky results can never yield `pass`; it yields `inconclusive`.

## Consequences
- The Tester result fits Team 4's contract unchanged, and a buggy change can never reach the merge gate as `succeeded`.
- A `succeeded` result may only carry `low` defects (for example a surviving mutant, ADR-0004); never `medium`, `high` or `critical`, whatever the category. **Updated 2026-12-09:** the first version also allowed `medium`; S4.2 made a Bandit Medium block, and one rule for every category (low never blocks, medium and above always block) now matches contract section 5 (PR #36).
- Team 4 currently retries the Builder on *every* non-`succeeded` Tester result, including `inconclusive` and Tester tool failures, where a retry does not help. We have asked Team 4 to route `needs_clarification` to a human and to skip the Builder retry when the first error is not `defects_found` (contract §6, question 1).
  - **Update 2026-12-05:** Team 4 (Kiefer, who works on the manager) agreed to route on `status` and `errors[0].code` this way (implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05). Our Product Owner had asked for a separate fail-closed `verdict` field; we kept this ADR because the agreed routing gives the same separation (change broken / Tester broke / inconclusive) with fields we already send, needs no contract change, and only `succeeded` reaches the merge gate, which is already fail-closed.
  - **Update 2026-12-05 (later):** Kiefer also agreed that `blocked_by_guardrail` (approval missing, protected branch, no test write scope, suspected prompt injection) goes to a human, like `needs_clarification`, and never retries the Builder. Implemented in the same commit (`NEEDS_A_HUMAN`).
- If Team 4 later adds a verdict field, this ADR is superseded through the RFC process.
