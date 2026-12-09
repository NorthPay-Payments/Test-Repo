# Tester Agent — Architecture Design Document section

**Status:** proposed Team 3 contribution for Team 4's integrated ADD; format, destination and final incorporation require Team 4 agreement. **Implementation baseline:** local `main` commit `4424251`. This draft distinguishes the running skeleton from planned design. S1.1, S4.1 and S4.2 are separate unmerged PR work, not capabilities integrated at this baseline. Team 4's current Govern-Repo implementation was not independently verified for this draft.

## 1. Purpose, responsibilities and boundaries

The Tester evaluates a Builder change against acceptance criteria and returns a contract-compliant result to Team 4. The intended system generates safe tests, executes relevant checks, reports defects and evidence, and avoids treating an unrun required check as a pass. Team 4 owns orchestration, recorded human approval, preparation and disposal of the review workspace, commits and the separate merge gate. The Tester does not commit, merge or push.

Team 4 calls `run(task, repo_path, config)` through the Tester adapter. The task and workspace contents are untrusted; the separate configuration carries trusted approval and operational settings. The standalone CLI is an additional entry point. A future external model provider is a separate trust boundary; the current mock is in-process.

## 2. Functional and nonfunctional requirements

Functional requirements include validating the task and result envelopes, checking recorded plan approval, deriving testable criteria and safe test cases, checking the authorized change and write scope, running tests and security checks, and returning an actionable result with required artifacts when applicable. These are requirements; their implementation status is in section 13.

Nonfunctional requirements include fail-closed handling of missing approval or incomplete required checks, treating ticket text and model output as data, protecting secrets and payment data, respecting allowed paths and trusted tool configuration, traceable step logging, bounded execution and budgets, and preserving the frozen Team 4 interface. Security controls not yet integrated must not be represented as guarantees.

## 3. Data-flow diagrams and module mapping

- [Level 0: Tester context](../diagrams/dfd-level0.md) shows Team 4's three inputs, workspace, settings, model, artifacts, log and F1–F9 boundary flows.
- [Level 1: Tester decomposition](../diagrams/dfd-level1.md) balances those external flows and identifies implemented and planned internal flows. Its process-to-module table is authoritative for the diagram; empty files are placeholders.

| Level 1 process | Principal module paths under `src/tester_agent/` | Baseline status |
| --- | --- | --- |
| 1 Validate envelope | `contract/models.py`, `contract/validation.py`, `adapter.py` | Implemented validation and addressable rejection handling |
| 2 Check guardrails | `guardrails/preflight.py`, `guardrails/scope.py`, `adapter.py` | Plan approval and supplied artifact-directory checks implemented; scope file empty |
| 3 Generate tests | `generation/criteria.py`, `generation/generator.py`, `llm/clients.py` | Generation files empty; internal mock probe implemented; S1.1 unmerged |
| 4 Run tests and measure coverage | `execution/runner.py`, `execution/diffparse.py`, `tools/sandbox.py`, `tools/git.py` | Empty placeholders |
| 5 Scan for security findings | `security/secret_scan.py`, `security/static_analysis.py` | Empty at baseline; S4.1 and S4.2 unmerged |
| 6 Run mutation tests | `quality/mutation.py` | Empty placeholder |
| 7 Determine verdict and report | `reporting/report.py`, `pipeline.py`, `adapter.py` | Reporting placeholder empty; skeleton result construction implemented |

## 4. Capability and technology architecture

The [capability and technology views](../diagrams/architecture.md) use shared identifiers and include a capability-to-technology mapping, implementation statuses, box descriptions and legends. They distinguish the internal mock from future external providers, Tester runtime scanning from development CI, and Team 4 configuration from local settings. The views are architecture, not a finalized execution sequence.

## 5. Tester sequences

The [Tester sequence document](../diagrams/sequence-tester.md) contains one diagram for the current skeleton and three connected diagrams for the illustrative intended workflow. The latter is not a fully approved order. Team 4 owns the integrated NP-101 sequence and must review it for consistency with its orchestration and both human approval gates.

## 6. Technology choices and architectural decisions

The Tester is Python with Pydantic v2 models, JSON Schema, YAML and environment-based configuration. The current entry points use a Python adapter and an `argparse` CLI. The planned Python toolchain includes pytest, pytest-cov and Bandit; Gitleaks is a separate executable. The current pipeline supports only its in-process `MockLLM` probe. ADR-0003 selects Gemini for the intended real model, Ollama as fallback and replay for evaluation; those choices do not imply implemented providers. `python-dotenv` is declared, but automatic `.env` loading is not implemented in the reviewed source.

ADRs [0001](../adr/0001-record-architecture-decisions.md)–[0007](../adr/0007-artifacts-generated-tests-and-budget.md) record decisions; [ADR-0002](../adr/0002-python-pytest-toolchain.md) and [ADR-0004](../adr/0004-changed-line-mutation-testing.md) are **Proposed**. The individual decisions are linked in section 15.

### Runtime AI design

At `4424251`, model selection accepts configured provider names, but the pipeline implements only an internal, fixed-string mock probe; it does not construct a generation prompt or contact an external model. ADR-0003 selects Gemini for the intended real provider, Ollama as fallback, mock for tests and replay for evaluation. Planned prompts treat acceptance criteria and ticket text as delimited, untrusted data rather than instructions, and use the necessary API shape instead of implementation bodies. The proposed pre-model security interface must protect sensitive input before any external call; its enforcement is not yet implemented. Generated output is intended to undergo syntax, AST and import-restriction checks before an authorized test write; this validation is also planned. ADR-0003 calls for evaluating Tester model quality, latency and cost on NP-101 to NP-103 and revisiting the choice; the planning results cited there are not Tester evaluation results.

## 7. Memory, retention and retrieval

The [architecture memory design](../diagrams/architecture.md#memory-design) describes three storage boundaries:

- **In-process state:** task, configuration, approval result, timer and result data are transient. No cross-run agent-memory subsystem is implemented.
- **Review workspace:** Team 4 supplies the temporary workspace and, under the contract, deletes it after the call. Planned test files are retrieved from that workspace for execution; the current pipeline does not read its source or diff.
- **Artifacts and JSONL:** the skeleton appends step events at `<artifacts root>/<run_id>/<task_id>/steps.jsonl`; it returns no log URI. Future reports and patches use the trusted artifact root and contract URIs when applicable. Root ownership depends on the supplied or local configuration. Retention, cleanup and access periods are unspecified and require agreement.

Avoiding raw secrets and payment values in prompts, logs and reports is an intended requirement. Runtime masking and scanning are not integrated at this snapshot and must not be claimed as an existing guarantee.

**Forgotten or not retained:** the current call's in-process working state is not preserved as cross-run agent memory; the mock response is ignored. Team 4's contract describes deleting the temporary review workspace after the call, so its working files are not retained there. These facts do not imply secure erasure, deletion of persistent logs or artifacts, or a provider retention policy. Raw secrets, card values, unnecessary source and prompt content are intended to be excluded from future logs and reports, but that exclusion is not yet enforced by an integrated runtime scanner. Retention and deletion policies for persistent artifacts and future provider interactions remain unspecified.

## 8. Security architecture and guardrails

The implemented approval check requires `PLAN_APPROVAL`, the matching run ID and boolean `approved: true`. The adapter validates a supplied artifacts directory. Intended controls include repository/base verification, protected-branch and write-scope checks, generated-code AST and import restrictions, trusted command configuration, sandboxed execution, runtime secret and static analysis, and protection of model inputs.

Generated test writes are restricted by the contract to the intersection of `tests/` and `constraints.allowed_paths`. The exact pre-model security interface remains proposed and requires agreement; an unsafe or inconclusive security decision must prevent the external model call, with result mapping still to be agreed. The planned subprocess wrapper does not by itself establish a stronger isolation guarantee.

## 9. Human approval and Team 4 integration

Team 4 records the human plan-approval decision and supplies the record in trusted config. A denied or missing plan approval prevents Builder execution in the intended orchestration; the Tester independently blocks a missing or invalid record before its provider check. Team 4 owns the separate merge-approval gate, commits and workspace cleanup. After a successful future Tester result, ADR-0007 describes a `generated_tests` patch that Team 4 checks and applies.

The frozen contract and ADRs report routing and artifact handling in Govern-Repo commit `0f4ac3c`; current Team 4 implementation has not been independently reverified for this draft. The prior sequence documented up to three total Builder attempts; the pinned Team 4 contract permits repair attempts 2 and 3. The frozen Tester contract and ADRs do not themselves specify that numerical limit, so Team 4 must confirm its current policy.

## 10. Verdict and frozen contract

The [Tester contract v1.0](../../contracts/TESTER_CONTRACT.md) is frozen; the envelope field `contract_version` remains `0.1`. Changes to the frozen interface require the documented RFC, ADR and affected-team agreement. Under [ADR-0005](../adr/0005-status-vs-verdict.md):

| Situation | Status / first error | Team 4 routing described by the contract |
| --- | --- | --- |
| Required checks pass | `succeeded` / none | Toward merge approval |
| Blocking defects | `failed` / `defects_found` | Builder repair with defects |
| Inconclusive or untestable criterion | `needs_clarification` / `inconclusive` or `untestable_criterion` | Human |
| Guardrail block | `blocked_by_guardrail` / relevant code | Human |
| Tester failure | `failed` / another code | Stop the run |

A required check that has not run cannot yield a pass. Team 4 handles agent timeouts, exceptions and invalid results under the contract. These routes describe the agreed interface, not independent verification of current Team 4 code.

## 11. Budget and observability

ADR-0007 records the agreed Tester budget of 20,000 tokens and 120 seconds and the intended priority of required checks over best-effort work. Full Tester-side enforcement remains planned. The contract assigns `budget_exceeded` when the relevant limit is hit; skipped checks must be visible and never reported as passed.

`StepLogger` currently records validation and approval outcomes and, on the approved mock path, `checks / not_run`. Adapter rejection before pipeline entry has no pipeline step log. Additional per-stage JSONL events are planned. The Tester records elapsed seconds; the mock path reports zero tests, iterations and tokens.

## 12. Testing and architecture verification

Use the contract schemas and samples, unit and adapter tests, and Team 4 compatibility tests to verify interface shape, approval ordering, logging and fail-closed behavior. Future integration tests must exercise scope, testability, safe generation, changed-line coverage, security checks and result routing without exposing secrets. Review diagram boundaries and F1–F9 balance, module mappings, implemented versus planned status, and consistency with the frozen contract. Teammate review is required for T6.2.1 and Team 4 consistency review for T6.2.2. Test and diagram-rendering results should be recorded when performed; this draft does not claim a new test run.

## 13. Current implementation status

At `4424251`, task/result models and validation, adapter and CLI entry points, trusted settings, plan-approval checking, JSONL logging and an internal mock probe are integrated. The approved mock path returns `needs_clarification / inconclusive` with zero tests run; no verification success is claimed. Full scope, generation, execution, coverage, security, mutation, budget enforcement and verdict/report aggregation remain planned in this snapshot. S1.1, S4.1 and S4.2 are in separate unmerged PR work.

## 14. Limitations and integration dependencies

1. Agree and implement the pre-model security interface, including result mapping, before sensitive source reaches a model.
2. Resolve Gitleaks history access and coverage of the Builder's uncommitted patch; a history scan alone cannot inspect a patch absent from commit history.
3. Resolve unchanged-line High Bandit finding classification versus the frozen contract's restrictions on High defects in `succeeded` results, without silently changing severity or the contract.
4. Integrate and verify S1.1, S4.1, S4.2 and remaining generation, scope, execution and verdict stories; agree their final ordering while preserving approval before testability and model invocation.
5. Confirm Team 4's current routing, retry limit, artifacts, cleanup, gates and integrated NP-101 sequence. Agree the final ADD format, diagram embedding, retention and access policies.
6. Refresh all views against the agreed submission snapshot and independently review rendered diagrams and the integrated ADD.

## 15. References and handoff

- [ADR-0001: architecture decision records](../adr/0001-record-architecture-decisions.md)
- [ADR-0002: Python and pytest toolchain](../adr/0002-python-pytest-toolchain.md) — Proposed
- [ADR-0003: model provider](../adr/0003-model-provider.md)
- [ADR-0004: changed-line mutation testing](../adr/0004-changed-line-mutation-testing.md) — Proposed
- [ADR-0005: status and verdict](../adr/0005-status-vs-verdict.md)
- [ADR-0006: Team 4 contract shape](../adr/0006-adopt-team4-contract-shape.md)
- [ADR-0007: artifacts, generated tests and budget](../adr/0007-artifacts-generated-tests-and-budget.md)
- [Frozen Tester contract v1.0](../../contracts/TESTER_CONTRACT.md), [schemas and samples](../../contracts/), and [pinned Builder contract](../../contracts/upstream/BUILDER_CONTRACT.v0.1.md)
- [Backlog: S6.2](../backlog/BACKLOG.md), [Sprint 1 planning](../sprints/sprint-1/planning.md), [Sprint 1 review](../sprints/sprint-1/review.md), [Sprint 1 retrospective](../sprints/sprint-1/retro.md), [Sprint 2 planning](../sprints/sprint-2/planning.md), [Sprint 2 review](../sprints/sprint-2/review.md), [Sprint 2 retrospective](../sprints/sprint-2/retro.md), [milestone AI Usage Note](AI_USAGE_NOTE.md), and [AI development log](../../AI_LOG.md). The Sprint 1 review records S6.1 done and S0.6 awaiting Team 4 confirmation; the retrospectives and Sprint 2 review contain unfinished placeholders, not completed sprint outcomes.

The diagram Markdown files contain the authoritative Mermaid source, legends and details. Team 4 can incorporate rendered copies into the integrated ADD while retaining source links and versioning, or embed the existing Mermaid source if the agreed format supports it. Confirm whether the integrated submission requires embedded diagrams, full ADR/contract copies or linked appendices; do not assume repository links alone satisfy the final submission requirements.
