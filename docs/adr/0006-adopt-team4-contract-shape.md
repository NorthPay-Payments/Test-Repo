# ADR-0006: Adopt Team 4's v0.1 envelope shape, with trusted settings in config

- **Status:** Accepted (Sprint 0)
- **Date:** 2026-12-04

## Context
Our first contract draft was written before Team 4 published code. On 2026-12-04 we compared it with Team 4's `contract.py` and `orchestrator.py` (Govern-Repo), which Team 2's Builder contract already matches. Our draft differed in ways that would make every integrated run fail:

| Part | Team 4 | Our first draft |
| --- | --- | --- |
| How the Tester is called | Python function `run(task, repo_path, config)` | CLI only |
| `inputs.repo_ref` | `branch`, `base` | added `commit` |
| `constraints` | `allowed_paths`, `no_new_dependencies`, `max_iterations` | added `max_generation_attempts`, `flaky_reruns`, `mutation_testing` |
| `outputs` | exactly `tests_run`, `defects`, `summary` | `branch`, `commit`, `verdict`, `tests_added`, `coverage`, `defects`, `summary`, `assumptions` |
| Defect | `id`, `severity`, `description`, optional `file`, `line` | `id`, `severity`, `category`, `title`, `criterion`, `location`, `evidence` |
| `metrics` | `iterations`, `tokens`, `seconds` | `generation_attempts`, `tokens`, `seconds` |
| IDs | `run-<digits>`, `t-<digits>` | free text, for example `run-demo-0001` |
| Commit and approval | trusted `config` (`base_commit`, `approval`) | envelope and an approvals file |

The brief says Team 4 owns the schema files (Appendix B), and integration is graded jointly (§12).

## Options considered
1. **Keep our shape and ask Team 4 to adapt.** Our draft carried richer outputs, but it would make Team 4 special-case one agent and delay integration.
2. **Keep our shape inside and add a translation layer at the edge only.** Possible, but the richer shape is never seen by anyone else, so it is cost without benefit.
3. **Adopt Team 4's shape at the boundary; keep rich detail in artifacts.** The envelope matches Team 4 exactly. Category, criterion, evidence and coverage go into the defect description and the report artifacts.

## Decision
Option 3.
- `tester_agent.adapter.run(task, repo_path, config)` is the entry point Team 4 calls. It returns a plain dict.
- Trusted settings move out of the envelope: `base_commit` and `approval` come from Team 4's `config`; `flaky_reruns`, `mutation_testing` and the coverage threshold come from `config/tester.config.yaml`.
- `constraints.max_iterations` replaces `max_generation_attempts`; `metrics.iterations` replaces `generation_attempts`.
- Internally the Tester keeps a richer `Finding`; `to_contract_defect` flattens it to Team 4's defect shape.
- The Tester never commits. It verifies the workspace Team 4 gives it, which Team 4 deletes afterwards.

## Consequences
- Our samples, schemas and contract tests now match Team 4, and Team 2's defects-in, defects-out loop works with our output.
- The Tester no longer returns coverage or the list of added tests in `outputs`; reviewers read them in the artifacts. Where artifacts and generated tests should live after the workspace is deleted is an open question for Team 4 (contract §6).
- The task schema is hand-written for now. When the Pydantic models exist, `scripts/export_schemas.py` regenerates it and the contract test keeps the two in sync.
  - **Update (S0.1/S0.2):** done. Both schemas are now generated from `tester_agent/contract/models.py`. Before replacing the hand-written versions, the old schema, the new schema and the Python validators were run on every sample plus edge cases (42 cases) and agreed on all of them.
