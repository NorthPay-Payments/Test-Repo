# Tester Agent — Architecture Design Document section

**Status:** Proposed Team 3 contribution for Team 4's integrated ADD. The final format, location and incorporation require Team 4 agreement. **Implementation baseline:** `main` commit `40cd9d1`. This document distinguishes implemented functionality from standalone components and planned integration. S1.1, S4.1 and S4.2 have been merged; their presence on `main` does not mean every capability is integrated into the pipeline. Team 4's current Govern-Repo implementation has not been independently verified for this update.

## 1. Purpose, responsibilities and boundaries

The Tester evaluates a Builder change against acceptance criteria and returns a contract-compliant result to Team 4. The intended system generates safe tests, executes relevant checks, reports defects and evidence, and avoids treating an unrun required check as a pass. Team 4 owns orchestration, recorded human approval, preparation and disposal of the review workspace, commits and the separate merge gate. The Tester does not commit, merge or push.

Team 4 calls `run(task, repo_path, config)` through the Tester adapter. The task and workspace contents are untrusted. Team 4 supplies the workspace path, approval, base commit, optional artifact root and approved dependencies separately from the task. The standalone CLI loads trusted local settings and reads approval records from the configured file. Generation currently reads local recordings. An external model call would cross a separate trust boundary.

## 2. Functional and nonfunctional requirements

Functional requirements include validating the task and result envelopes, checking recorded plan approval, deriving testable criteria and safe test cases, checking the authorized change and write scope, running tests and security checks, and returning an actionable result with required artifacts when applicable. These are requirements; their implementation status is in section 13.

Nonfunctional requirements include fail-closed handling of missing approval or incomplete required checks, treating ticket text and model output as data, protecting secrets and payment data, respecting allowed paths and trusted tool configuration, traceable step logging, bounded execution and budgets, and preserving the frozen Team 4 interface. Security controls not yet integrated must not be represented as guarantees.

## 3. Data-flow diagrams and module mapping

The linked DFDs, capability and technology views, and Tester sequence have been refreshed from `4424251` to `40cd9d1`. They distinguish implemented behavior, standalone components and planned integration.

- [Level 0: Tester context](../diagrams/dfd-level0.md) shows Team 4's three inputs, workspace, settings, model, artifacts, log and F1–F9 boundary flows.
- [Level 1: Tester decomposition](../diagrams/dfd-level1.md) balances those external flows and identifies internal flows at the diagram's baseline. The table below reflects `40cd9d1`.

| Level 1 process | Principal module paths under `src/tester_agent/` | Baseline status |
| --- | --- | --- |
| 1 Validate envelope | `contract/models.py`, `contract/validation.py`, `adapter.py`, `pipeline.py` | Integrated task and result validation, including adapter rejection handling when the task can be correlated. |
| 2 Check guardrails | `guardrails/preflight.py`, `guardrails/scope.py`, `tools/git.py`, `adapter.py` | Integrated plan approval, protected target branch, workspace HEAD comparison when a base commit is configured, and effective test-write scope checks. The adapter checks a supplied artifact directory. The generated-test patch scope helper is standalone. |
| 3 Generate tests | `generation/criteria.py`, `generation/generator.py`, `llm/clients.py` | Integrated acceptance-criteria parsing and testability checks (S1.1), followed by replay-backed test generation with path, source and traceability checks. Generated tests stay in memory. Workspace writes and external model calls remain unimplemented. |
| 4 Run tests and measure coverage | `execution/runner.py`, `execution/diffparse.py`, `tools/sandbox.py` | The sandbox and tool runner are implemented (`tools/sandbox.py`, PR #38): a temporary copy of the workspace with a scrubbed environment, an allowlisted command runner with a timeout, and no network (`unshare` on Linux). Where it cannot isolate the network, it refuses to run generated tests (`SandboxUnavailable`). The runner and diff parser are still empty placeholders, and the pipeline does not use the sandbox yet. The pipeline records verification checks as `not_run` after generation and measures no coverage. |
| 5 Scan for security findings | `security/secret_scan.py`, `security/static_analysis.py`, `security/status.py` | Standalone secret scanning (S4.1) provides line scanning and redacted Gitleaks scanning of history and uncommitted changes. Standalone Bandit scanning (S4.2) checks selected Python files and can classify findings against supplied added lines. Neither scanner is wired into the pipeline. |
| 6 Run mutation tests | `quality/mutation.py` | Empty placeholder. The pipeline runs no mutation tests. |
| 7 Determine verdict and report | `reporting/report.py`, `pipeline.py`, `adapter.py` | Standalone S2.3 rules evaluate blocking findings, required checks, changed-line coverage, flaky tests and untested criteria, and map verdicts to contract statuses and error codes. The pipeline builds validated results and returns `needs_clarification / inconclusive` after generation. It does not invoke the verdict rules or aggregate check evidence into a report. |

## 4. Capability and technology architecture

The capability and technology views use shared identifiers, capability mappings and implementation annotations for `40cd9d1`. They distinguish Tester runtime scanning from development CI and Team 4 configuration from local settings. [Capability and technology views](../diagrams/architecture.md)

## 5. Tester sequences

The Tester sequence document shows the implementation at `40cd9d1` and three linked parts of the intended workflow. The order of the remaining integration steps still needs agreement. Team 4 owns the integrated NP-101 sequence and its alignment with orchestration and both human approval gates. [Tester sequence document](../diagrams/sequence-tester.md)

## 6. Technology choices and architectural decisions

The Tester uses Python, Pydantic v2, JSON Schema, validated YAML settings and selected environment overrides. Local settings come from `TESTER_CONFIG`, the source checkout or the packaged defaults. They include the prompt template, recording directory and check settings. The adapter applies Team 4's workspace and trusted overrides. The CLI uses `argparse`. Bandit and the Gitleaks executable have standalone scanner interfaces. The planned test and coverage toolchain uses pytest and pytest-cov. `python-dotenv` is declared, and automatic `.env` loading remains unimplemented.

ADRs [0001](../adr/0001-record-architecture-decisions.md)–[0007](../adr/0007-artifacts-generated-tests-and-budget.md) record decisions; [ADR-0002](../adr/0002-python-pytest-toolchain.md) and [ADR-0004](../adr/0004-changed-line-mutation-testing.md) are **Proposed**. The individual decisions are linked in section 15.

### Runtime AI design

After approval and preflight, the pipeline parses acceptance criteria and returns `needs_clarification` / `untestable_criterion` when they need clarification. For both `mock` (the default setting) and `replay`, the pipeline uses `ReplayLLM` to load a ticket-and-task recording or a ticket-level fallback. `MockLLM` remains a standalone test client. A missing recording yields `needs_clarification` / `inconclusive`. Gemini and Ollama are accepted configuration values and return `failed` / `provider_unavailable` at runtime. ADR-0003 selects Gemini as the intended real provider and Ollama as fallback, with Tester quality, latency and cost measurements planned for Sprint 3 on NP-101 to NP-103.

The pipeline fills a versioned prompt template with the ticket ID, task title, delimited acceptance criteria and API shapes from top-level workspace Python files. It validates returned test paths, source and criterion traceability in memory. The task's `max_iterations` caps repair attempts, with zero repairs when omitted. Each replay attempt receives the same recorded reply. Pre-model security enforcement and its result mapping remain open before any external provider is enabled.

## 7. Memory, retention and retrieval

The architecture memory view and the summary below describe the three storage boundaries at `40cd9d1`. [Architecture memory view](../diagrams/architecture.md#memory-design)

- **In-process state.** Task, settings, parsed criteria, prompt history, generated test candidates, timer and result data are transient. The Tester has no cross-run agent memory.
- **Review workspace.** Team 4 supplies the temporary workspace and deletes it after the call under the contract. The pipeline reads top-level Python source for API shapes and looks up local modules for import validation. Working-tree diff extraction, test writes and execution remain pending.
- **Artifacts and JSONL.** The pipeline appends step events under `<artifacts root>/<run_id>/<task_id>/steps.jsonl`. The root comes from Team 4's supplied artifact directory or trusted local settings. Results currently carry an empty artifact list. Persistent log and future artifact access, retention and cleanup still need agreement.

Standalone scanners return masked or sanitized findings. The pipeline does not invoke them, so those controls do not protect runtime prompts or future report artifacts.

Replay prompts and generated candidates are scoped to the call. Recorded replies already on disk and JSONL step logs can outlive it. Workspace deletion follows Team 4's contract. Retention for a future external provider remains open.

## 8. Security architecture and guardrails

The pipeline requires `PLAN_APPROVAL`, the matching run ID and boolean `approved: true`. It then blocks protected target branches, compares workspace `HEAD` with the trusted base commit when configured, and requires an effective test-write root. The adapter checks that a supplied artifact directory is absolute and outside the workspace. Generation checks candidate paths, syntax, AST and imports using local modules and trusted approved dependencies, and checks traceability to acceptance criteria.

The contract restricts generated test writes to the intersection of `tests/` and `constraints.allowed_paths`. Candidate paths are checked in memory. Applying or exporting a generated-test patch, verifying the Builder scope from the working-tree diff, sandboxing execution, running the scanners in the pipeline and screening inputs before an external model call remain open. The pre-model decision interface and contract result mapping still need agreement.

## 9. Human approval and Team 4 integration

Team 4 records the human plan approval and supplies it in trusted config. The Tester blocks missing or invalid approval before preflight, testability and provider selection. Team 4 owns the separate merge-approval gate, commits and workspace cleanup. ADR-0007 defines how Team 4 checks and applies a `generated_tests` patch after a successful Tester result. The Tester does not emit that patch at this baseline.

The frozen contract and ADRs report routing and artifact handling in Govern-Repo commit `0f4ac3c`; current Team 4 implementation has not been independently reverified for this draft. The prior sequence documented up to three total Builder attempts; the pinned Team 4 contract permits repair attempts 2 and 3. The frozen Tester contract and ADRs do not themselves specify that numerical limit, so Team 4 must confirm its current policy.

## 10. Verdict and frozen contract

The [Tester contract v1.0](../../contracts/TESTER_CONTRACT.md) is frozen; the envelope field `contract_version` remains `0.1`. Team 4 records the freeze in its ADR 0001, which stays Proposed until a real verdict on an uncommitted patch (condition 5) and Team 2's `repair_context` (condition 6) are settled. Team 3 has proposed that Tester envelopes carry `1.0` from freeze day, pending Team 4's agreement. Changes to the frozen interface require the documented RFC, ADR and affected-team agreement. Under [ADR-0005](../adr/0005-status-vs-verdict.md):

| Situation | Status / first error | Team 4 routing described by the contract |
| --- | --- | --- |
| Required checks pass | `succeeded` / none | Toward merge approval |
| Blocking defects | `failed` / `defects_found` | Builder repair with defects |
| Inconclusive or untestable criterion | `needs_clarification` / `inconclusive` or `untestable_criterion` | Human |
| Guardrail block | `blocked_by_guardrail` / relevant code | Human |
| Tester failure | `failed` / another code | Stop the run |

The standalone S2.3 rules implement the verdict-to-status and first-error mapping. Medium and higher defects block. Blocking defects take precedence over inconclusive evidence. Missing or untrusted required-check evidence, including `not_applicable` for a required check, flaky tests, untested criteria, and missing or below-threshold changed-line coverage yield inconclusive when no blocking defect exists. Coverage is a fraction and the configured default is `0.8`. The pipeline returns its own status directly. Collecting and translating findings, invoking these rules and emitting reports remain integration work.

## 11. Budget and observability

ADR-0007 records the agreed budget of 20,000 tokens and 120 seconds, with required checks ahead of best-effort work. The pipeline caps generation repair attempts and reports elapsed seconds, attempts and zero tokens for replay. Tester-side time and token budget enforcement, prioritization across checks, and `budget_exceeded` handling remain pending.

`StepLogger` appends `run_id`, `task_id`, `step` and `outcome`. The pipeline logs validation and approval, failed branch, commit or write-scope checks or a preflight pass, testability and provider failures when reached, and the generation outcome. Successful generation logs `checks / not_run` and returns `needs_clarification` / `inconclusive` with zero tests run. A missing recording logs `generation / not_run` and returns inconclusive earlier. Adapter rejections before pipeline entry produce no pipeline log. The result has no log URI.

## 12. Testing and architecture verification

Use the contract schemas and samples, unit and adapter tests, and Team 4 compatibility tests to verify envelope shape, approval ordering, logging and failure handling. End-to-end verification still needs an uncommitted Builder patch, generated tests, working-tree diff and changed-line coverage, scanner evidence, and verdict and artifact routing without exposing sensitive data. Review diagram boundaries and F1–F9 balance when refreshing the views. Teammate review is required for T6.2.1 and Team 4 consistency review for T6.2.2.

## 13. Current implementation status

At `40cd9d1`, the adapter and CLI validate envelopes and use trusted settings. The pipeline checks plan approval, preflight and criterion testability, then generates and validates replay-backed test candidates in memory. Successful generation still returns `needs_clarification` / `inconclusive` with zero tests run, empty defects and no artifacts. Secret scanning (S4.1), Bandit (S4.2) and the S2.3 verdict rules are standalone. Working-tree diff extraction, workspace test writes, test execution, changed-line coverage, flaky reruns, mutation testing, scanner integration, verdict aggregation, report and patch artifacts, and budget enforcement across stages remain pending.

## 14. Limitations and integration dependencies

1. Agree and implement pre-model security checks and result mapping before enabling external providers. Keep provider evaluation, input masking and retention decisions open.
2. Integrate the standalone secret scanners and verify history availability, tool availability and uncommitted patch coverage in Team 4's real workspace. The Gitleaks interface already snapshots dirty changes in an isolated clone. The pipeline still needs to supply scope and consume the result.
3. Resolve how Bandit findings become verdict inputs and contract defects. Bandit marks Medium and High findings on added lines as blocking and retains severity on unchanged lines. The standalone verdict rules block every supplied Medium or higher defect, and the frozen contract bars High defects on `succeeded` results. Agree how to represent unchanged-line High findings without downgrading them or changing the frozen contract implicitly.
4. Implement working-tree diff and scope verification, generated-test writes and patch export, test execution and coverage, and budget handling. Feed verified change scope to Bandit and integrate the verdict rules with check and defect aggregation, result construction and artifact generation. Verify the full flow on an uncommitted patch and keep required checks fail-closed.
5. Confirm current Team 4 routing, retry limits, artifact handling, cleanup and gates against the integrated NP-101 sequence. Confirm the upstream ADR 0001 acceptance conditions, including a real verdict on an uncommitted patch and Team 2's `repair_context`.
6. Review how the refreshed `40cd9d1` diagrams appear in the integrated ADD and confirm its format, diagram embedding, retention and access policies.

## 15. References and handoff

- [ADR-0001: architecture decision records](../adr/0001-record-architecture-decisions.md)
- [ADR-0002: Python and pytest toolchain](../adr/0002-python-pytest-toolchain.md) — Proposed
- [ADR-0003: model provider](../adr/0003-model-provider.md)
- [ADR-0004: changed-line mutation testing](../adr/0004-changed-line-mutation-testing.md) — Proposed
- [ADR-0005: status and verdict](../adr/0005-status-vs-verdict.md)
- [ADR-0006: Team 4 contract shape](../adr/0006-adopt-team4-contract-shape.md)
- [ADR-0007: artifacts, generated tests and budget](../adr/0007-artifacts-generated-tests-and-budget.md)
- [Frozen Tester contract v1.0](../../contracts/TESTER_CONTRACT.md), [schemas and samples](../../contracts/), and [pinned Builder contract](../../contracts/upstream/BUILDER_CONTRACT.v0.1.md)
- [Backlog: S6.2](../backlog/BACKLOG.md), [Sprint 1 planning](../sprints/sprint-1/planning.md), [Sprint 1 review](../sprints/sprint-1/review.md), [Sprint 1 retrospective](../sprints/sprint-1/retro.md), [Sprint 2 planning](../sprints/sprint-2/planning.md), [Sprint 2 review](../sprints/sprint-2/review.md), [Sprint 2 retrospective](../sprints/sprint-2/retro.md), [milestone AI Usage Note](AI_USAGE_NOTE.md), and [AI development log](../../AI_LOG.md). The Sprint 1 review records S6.1 as done. The Sprint 1 review and Sprint 2 plan record S0.6 as carried into Sprint 2 and completed on December 8, 2026, after Team 4 confirmed T0.6.2. The retrospectives and Sprint 2 review contain unfinished placeholders, not completed sprint outcomes.

The diagram Markdown files contain the authoritative Mermaid source, legends and details. Team 4 can incorporate rendered copies into the integrated ADD while retaining source links and versioning, or embed the existing Mermaid source if the agreed format supports it. Confirm whether the integrated submission requires embedded diagrams, full ADR/contract copies or linked appendices; do not assume repository links alone satisfy the final submission requirements.
