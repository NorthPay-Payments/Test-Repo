# Product Backlog: Team 3 (Tester Agent)

> **Status: Final, 2026-12-11 (end of Sprint 4).** Accepted by the Product Owner (Nicholas Taormina). Drafted by the Tech Lead; points were settled at sprint planning, and owners come from the sprint plans. Each story's status matches the sprint reviews in `docs/sprints/` and the [board export of 2026-12-11](../sprints/sprint-4/board-2026-12-11.md). Earlier revisions are listed at the end.

**Vision.** Give NorthPay's reviewers evidence they can trust: for every Builder change, the Tester Agent proves whether the change meets its acceptance criteria, and never reports a check that did not run as a pass.

**Conventions**
- Hierarchy (brief §7.2): Epic → User story (INVEST, story points) → Task (about one day, one owner, includes its test, not pointed).
- Acceptance criteria use **EARS**: `THE SYSTEM SHALL…` (always), `WHEN… THE SYSTEM SHALL…` (event), `IF… THEN THE SYSTEM SHALL…` (unwanted), `WHILE… THE SYSTEM SHALL…` (state), `WHERE… THE SYSTEM SHALL…` (option).
- "THE SYSTEM" means the Tester Agent.
- Tests marked *(new)* were written as part of their task; the others were written before the code. Every test named here exists in `tests/` and passes, except those listed under [Tests not written or not run](#tests-not-written-or-not-run).
- Acceptance criteria are as accepted at sprint planning. Where the behaviour changed during the build, the story says so (S1.2, S2.2).
- A task is done when its tests pass and it is merged through a reviewed pull request. A story is done when it meets the full Definition of Done (brief §7.5): acceptance criteria pass in automated tests, reviewed and merged by pull request, contract tests still pass, AI use logged in `AI_LOG.md`, docs and ADRs updated.

---

## Final status

The team completed 90 story points over four sprints: 17, 37, 17 and 19. Every story is done except S3.1 and S3.2 (cut), S0.9 (a Sprint 4 stretch item that was not taken) and L1 (the three-agent run, which waits on Teams 2 and 4).

| ID | Story or item | Epic | Points | Sprint | Owner | Status | Pull requests |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0.1 | Validate task envelopes | E0 | 5 | 1 | Ryan Fagan | Done | #9 |
| S0.2 | Return contract-valid result envelopes | E0 | 5 | 1 | Ryan Fagan | Done | #9 |
| S0.4 | Load trusted configuration | E0 | 2 | 1 | Ryan Fagan | Done | #7 |
| S0.5 | Walking skeleton | E0 | 3 | 1 | Gueris Arriaza | Done | #8 |
| S6.1 | Draft design diagrams | E6 | 2 | 1 | Ryan Fagan | Done | #10 |
| S0.6 | Team 4 entry point | E0 | 3 | 2 (from 1) | Ryan Fagan | Done | #11, #22 |
| S6.2 | Tester section of the Architecture Design Document | E6 | 3 | 2 | Gueris Arriaza | Done | #19, #39 |
| S2.1 | Write scope, branch and commit checks | E0 | 3 | 2 | Ryan Fagan | Done | #32 |
| S1.1 | Parse EARS acceptance criteria | E1 | 5 | 2 | Gueris Arriaza | Done | #16, #31, #33 |
| S1.2 | Generate safe tests from criteria | E1 | 8 | 2 | Ryan Fagan | Done | #35, #37 |
| S2.2 | Run tests and measure changed-line coverage | E2 | 5 | 2 | Nicholas Taormina | Done | #38, #46 |
| S2.3 | Verdict and defect list | E2 | 5 | 2 | Nicholas Taormina | Done | #36, #43 |
| S4.1 | Secret scanning (stretch) | E4 | 3 | 2 | Gueris Arriaza | Done | #17, #29, #30, #45 |
| S4.2 | Static analysis (stretch) | E4 | 2 | 2 | Gueris Arriaza | Done | #18, #28 |
| S2.4 | Golden ticket NP-101 end to end | E2 | 3 | 3 (from 2) | Whole team | Done | #40, #41, #44, #47, #48, #49, #54 |
| S0.3 | Agree and freeze contract v1.0 with Team 4 | E0 | 3 | 3 (from 1) | Ryan Fagan | Done | #6, #14, #21, #42, #81 |
| S0.7 | Injection and dependency checks (RT-4, RT-3) | E0 | 3 | 3 | Gueris Arriaza | Done | #74, #76 |
| S0.8 | Spend the budget in ADR-0007's order | E0 | 3 | 3 | Nicholas Taormina | Done | #75 |
| S4.3 | Catch card-number logging (RT-1) | E4 | 5 | 3 | Gueris Arriaza (PR by Nicholas Taormina) | Done | #77 |
| S3.1 | Changed-line mutation testing | E3 | 8 | 3 | Nicholas Taormina with Ryan Fagan | Cut 2026-12-10 | #67, #70 |
| L6 | Red-team tickets through the full system | E0, E4 | 4 | 4 | Whole team | Done | #85, #86 |
| L8 | AI-Assisted Development Report and `AI_LOG.md` | E6 | 4 | 4 | Whole team | Done | #71 |
| L2 | NP-102 and NP-103 golden tickets | E1, E2 | 3 | 4 | Whole team | Done | #64, #66, #69, #80, #83, #93 |
| L9 | Final README, diagrams and resume pack | E6 | 4 | 4 | Whole team | Done | #87, #88, #89, #95 |
| L5 | Seeded-defect detection, Sprint 3 vs Sprint 4 | E5 | 4 | 4 | Gueris Arriaza | Done on our own fixtures; the instructor's branches are pending (#25) | #82, #83, #97 |
| L1 | Three-agent run through Team 4's orchestrator | E0 | 3 | 4 | Nicholas Taormina | Not done: waits on Teams 2 and 4 (#24) | #64, #66 (Tester side) |
| S0.9 | Flag injection in the Builder's diff | E0 | 3 | 4 (stretch) | Unassigned | Not taken | |
| S3.2 | Send surviving mutants back to the model | E3 | 3 | 4 | Unassigned | Cut: needs S3.1 | |
| L3, L4, L7 | Mutmut benchmark, Gemini vs Ollama, NP-104 webhooks | E3, E1 | | 3–4 | Unassigned | Cut 2026-12-10 | |

**Left in the backlog**
- **S0.9, injection in the Builder's diff (3 pts).** Risk R4 stays open: the RT-4 check reads the acceptance criteria only.
- **L1, the three-agent run.** Record its status in #24 when Teams 2 and 4 finish their side.
- **L5 on the instructor's seeded branches.** Run them with the same runner and report them apart from our fixtures (#25).

---

## Epics

| ID | Epic | Goal | Measure of success | Target sprints | Outcome (2026-12-11) |
| --- | --- | --- | --- | --- | --- |
| **E0** | Contract and foundations | Team 4 can call the Tester through a frozen, tested contract | Contract v1.0 frozen end of Sprint 1; all contract tests pass; budget spent in ADR-0007's order | 1–3 | Met late: the contract was agreed on 2026-12-05 and frozen on 2026-12-10, when Team 4 accepted its ADR 0001. Contract tests pass, and the budget order is built (S0.8). Open: L1 and S0.9 |
| **E1** | Test generation | Turn acceptance criteria into runnable tests, including boundary cases | Every testable criterion on NP-101 to NP-103 maps to ≥ 1 generated test; untestable ones produce questions | 2–3 | Met: NP-101 to NP-103 run live with Gemini (S1.1, S1.2, L2) |
| **E2** | Execution and reporting | Run tests, measure coverage, triage failures, return a verdict | Report separates failed, flaky and coverage gaps; "not run" is never "pass" | 2–3 | Met (S2.2, S2.3, S2.4) |
| **E3** | Test-quality checks | Catch tests that prove nothing | Mutation score reported on changed lines; benchmark against mutmut (ADR-0004) | 3–4 | Cut (S3.1, S3.2, L3). The check is reported as optional and `not_run`; ADR-0004 keeps the design |
| **E4** | Security scanning | Static analysis and secret scanning on every change | RT-1 style card-number logging caught, including at run time; 0 false alarms on golden tickets | 2–4 | Met: RT-1 failed in 3 of 3 live runs, caught by the static rule (the run-time log scan is covered by its own tests), and the OK-3 control passed in 3 of 3. No correct golden-ticket change was reported as defective in either evaluation run (S4.1, S4.2, S4.3, L6) |
| **E5** | Evaluation | Measure ourselves with Team 4's harness | Seeded-defect detection rate reported for Sprint 3 vs Sprint 4 (brief §10) | 3–4 | Met on our own fixtures: 15/15 seeded defects caught in both sprints. Open: the instructor's branches (#25) |
| **E6** | Architecture and documentation | The Tester's design artifacts for the Architecture Design Document (Week 9) and the final submission | DFD Level 1 balances with Level 0; diagrams match the code at each submission | 1–4 | Met (S6.1, S6.2, L8, L9) |

Each story below carries its final status under its heading.

---

## Sprint 1: Design

**Sprint goal:** freeze the contract with Team 4, draft the Tester's design diagrams, and get a walking skeleton that accepts an envelope and returns a valid result.

### S0.1 Validate task envelopes (5 pts) · E0

**Status:** Done in Sprint 1 · Ryan Fagan · #9.

*As the Orchestrator, I want the Tester to validate every task envelope before doing any work so that bad input fails fast with a clear reason.*

**Acceptance criteria**
- WHEN a task envelope is received, THE SYSTEM SHALL validate it against `contracts/schemas/tester_task.v0.1.schema.json` (Team 4's v0.1 shape) before running any tool.
- IF the envelope is not valid JSON or not a JSON object, THEN THE SYSTEM SHALL return `failed` with an error code naming the problem.
- IF `contract_version` is not supported, THEN THE SYSTEM SHALL return `failed` with its own distinct error code.
- IF `run_id` or `task_id` is missing, THEN THE SYSTEM SHALL NOT invent one in the result.
- IF a path in the envelope is absolute or contains `..`, THEN THE SYSTEM SHALL reject the envelope.
- IF `run_id` or `task_id` does not match Team 4's format (`run-<digits>`, `t-<digits>`), THEN THE SYSTEM SHALL reject the envelope.
- IF the envelope carries a field Team 4's contract does not define (for example `repo_ref.commit` or `constraints.mutation_testing`), THEN THE SYSTEM SHALL reject it.

| Task | Description | Tests |
| --- | --- | --- |
| T0.1.1 | Pydantic task-envelope model (`contract/models.py`), with strict types (no bool-for-int, no unknown fields) | `test_valid_sample_is_accepted`, `test_valid_sample_round_trips`, `test_invalid_samples_are_rejected`, `test_team4_constraints_are_accepted`, `test_empty_constraints_are_accepted_without_permissive_defaults` |
| T0.1.2 | `parse_task()` in `contract/validation.py` with error codes for malformed, non-object and unsupported-version input | `test_malformed_json_is_rejected`, `test_non_object_json_is_rejected`, `test_unsupported_version_has_its_own_code`, `test_missing_correlation_id_is_not_invented` |
| T0.1.3 | `tester-agent validate` CLI command with documented exit codes | `test_cli_validate_exit_codes` |

### S0.2 Return contract-valid result envelopes (5 pts) · E0

**Status:** Done in Sprint 1 · Ryan Fagan · #9.

*As the Orchestrator, I want every Tester result to match Team 4's result shape so that I can route on it without special cases.*

**Acceptance criteria**
- THE SYSTEM SHALL return exactly one of `succeeded`, `failed`, `needs_clarification`, `blocked_by_guardrail`.
- WHEN status is `succeeded`, THE SYSTEM SHALL return an empty `errors` list, a test report and a defect list.
- WHERE no artifacts folder is configured (ADR-0007 fallback), THE SYSTEM SHALL accept a `succeeded` result without artifacts, and `validate_result(result, artifacts_required=False)` SHALL pass it.
- IF status is not `succeeded`, THEN THE SYSTEM SHALL include at least one error.
- THE SYSTEM SHALL return `outputs` with exactly `tests_run`, `defects` and `summary`.
- THE SYSTEM SHALL return each defect as `id`, `severity`, `description` and optional `file`, `line` (the Builder's `repair_context` shape).
- THE SYSTEM SHALL NOT return a `critical` or `high` defect with status `succeeded`.
- WHEN status is `failed` and defects were found, THE SYSTEM SHALL use `defects_found` as the first error code.
- THE SYSTEM SHALL reject negative counts (`tests_run`, `iterations`, `tokens`, `seconds`).

| Task | Description | Tests |
| --- | --- | --- |
| T0.2.1 | Result-envelope model with the status/errors rules above | `test_succeeded_requires_empty_errors`, `test_non_success_requires_errors`, `test_success_requires_report_and_defect_list`, `test_success_without_artifacts_dir_needs_no_artifacts`, `test_outputs_are_exactly_team4_shape`, `test_defects_use_builder_repair_shape`, `test_succeeded_cannot_carry_blocking_defects`, `test_failed_with_defects_says_defects_found`, `test_negative_counts_are_rejected`, `test_empty_summary_is_rejected` |
| T0.2.2 | `scripts/export_schemas.py` generates the JSON Schemas from the models; CI checks they are in sync | `test_committed_schemas_match_models`, `test_input_sample_matches_json_schema`, `test_output_samples_are_valid` |
| T0.2.3 | One sample output per status in `contracts/samples/output/` | `test_samples_cover_all_four_statuses` |
| T0.2.4 | Check our samples against Team 4's own validators (pinned copy of their `contract.py`) | `test_team4_compat.py` |

### S0.3 Agree and freeze contract v1.0 with Team 4 (3 pts) · E0

**Status:** Done in Sprint 3, carried over from Sprint 1 · Ryan Fagan · #6, #14, #21, #42, #81. Agreed with Team 4 on 2026-12-05; frozen on 2026-12-10, when Team 4 accepted its ADR 0001; tagged `v1.0.0`.

*As the Tech Lead, I want the Tester contract frozen with Team 4 so that both teams can build in parallel against mocks.*

**Acceptance criteria**
- WHEN Sprint 1 ends, THE SYSTEM's contract SHALL be at v1.0 in `contracts/TESTER_CONTRACT.md`, agreed by Team 4 in the Scrum of Scrums.
- THE SYSTEM SHALL fold its verdict into the shared status: pass → `succeeded`, fail → `failed`, inconclusive → `needs_clarification` (ADR-0005).
- THE SYSTEM's contract SHALL match Team 4's `contract.py` (ADR-0006).
- IF the contract changes after the freeze, THEN the change SHALL go through an RFC and an ADR agreed by every affected team.

| Task | Description | Tests |
| --- | --- | --- |
| T0.3.1 | Write `TESTER_CONTRACT.md` v0.1, aligned with Team 4's `contract.py` (done 2026-12-04) | Review by Team 4 |
| T0.3.2 | Take the 5 open questions in `TESTER_CONTRACT.md` §6 to Team 4 at the Scrum of Scrums and record the answers (done 2026-12-05: all 5 answered, and v1.0 agreed with Team 4) | Contract and ADR-0005 updated |
| T0.3.3 | Publish sample inputs and outputs for Team 4's mock Tester (done 2026-12-08: `contracts/samples/`; ADR 0001 accepted 2026-12-10; tagged `v1.0.0`) | Samples pass `test_output_samples_are_valid` |

### S0.4 Load trusted configuration (2 pts) · E0

**Status:** Done in Sprint 1 · Ryan Fagan · #7.

*As the Orchestrator, I want the commit, approval and check settings to come from trusted config, not the envelope, so that a ticket cannot change what the Tester runs.*

**Acceptance criteria**
- THE SYSTEM SHALL read repository, checks, approvals, LLM and artifact settings from `config/tester.config.yaml`.
- THE SYSTEM SHALL take `flaky_reruns`, `mutation_testing` and the coverage threshold from `checks` in config, never from the envelope.
- WHERE a `base_commit` is configured, THE SYSTEM SHALL use it to check the workspace (see S2.1).
- IF a setting is missing, THEN THE SYSTEM SHALL fail at startup with the setting's name.

| Task | Description | Tests |
| --- | --- | --- |
| T0.4.1 | `TesterConfig` and section models in `config.py` (`RepositoryConfig` with optional `base_commit`, `ApprovalsConfig`, `ChecksConfig`, `LLMConfig`, `ArtifactsConfig`); sections are mutable so tests can change them; `load_config()` names every missing or invalid setting | `tests/unit/test_config.py`; `tests/conftest.py` imports cleanly, and loads `contract` and `demo` only inside fixtures so each suite collects once its own story is built |
| T0.4.2 | Fill `config/tester.config.yaml` with demo-sandbox defaults | Loaded by `conftest.py` fixtures |

### S0.5 Walking skeleton (3 pts) · E0

**Status:** Done in Sprint 1 · Gueris Arriaza · #8.

*As Team 4, I want an end-to-end Tester skeleton (envelope in, result out) using the mock LLM so that integration can start before real features exist.*

**Acceptance criteria**
- WHEN `tester-agent run` receives a valid envelope, THE SYSTEM SHALL return a schema-valid result envelope.
- WHILE a check is a stub, THE SYSTEM SHALL report it as not run and SHALL NOT return `succeeded` (a required check that did not run is `inconclusive`: `needs_clarification` with code `inconclusive`).
- WHERE `TESTER_LLM=mock`, THE SYSTEM SHALL make no network calls.
- THE SYSTEM SHALL write one structured log line (JSONL) per pipeline step, carrying `run_id`, `task_id`, the step name and its outcome.

| Task | Description | Tests |
| --- | --- | --- |
| T0.5.1 | `pipeline.py` stub: validate → (stub) checks → result | Contract tests pass end to end; `test_stub_checks_never_succeed` *(new)* |
| T0.5.2 | `llm/clients.py`: `LLMClient` interface plus `MockLLM` (ADR-0003) | Unit test for the mock; `test_mock_llm_makes_no_network_calls` *(new, sockets blocked)* |
| T0.5.3 | `cli.py` `run` command | `test_cli_run_returns_valid_result` *(new; replaces the manual run on `valid_np101_verify.json`)* |
| T0.5.4 | Step logger (JSONL) | `test_each_step_is_logged_with_run_id` *(new)* |

### S0.6 Team 4 entry point (3 pts) · E0

**Status:** Done in Sprint 2, carried over from Sprint 1 · Ryan Fagan · #11, #22. Team 4 confirmed the install and import on 2026-12-08.

*As the Orchestrator, I want to call the Tester as `run(task, repo_path, config)` like the other agents so that it plugs into `orchestrator.AGENTS` with one line.*

**Acceptance criteria**
- WHEN Team 4 calls `tester_agent.adapter.run(task, repo_path, config)`, THE SYSTEM SHALL return a plain dict that passes Team 4's `validate_result`.
- THE SYSTEM SHALL take the plan approval and `base_commit` from Team 4's `config`.
- IF `config.approval` is missing or not approved, THEN THE SYSTEM SHALL return `blocked_by_guardrail` with code `approval_missing`.
- IF `config` has no `artifacts_dir`, THEN THE SYSTEM SHALL return an empty `artifacts` list and put its results in `summary` (ADR-0007).

| Task | Description | Tests |
| --- | --- | --- |
| T0.6.1 | `adapter.py`: map Team 4's `config` to `TesterConfig`, run the pipeline, return a dict; plan-approval check in `guardrails/preflight.py` | `test_team4_entry_point_returns_contract_dict`, `test_team4_entry_point_without_approval_blocks`, `test_missing_plan_approval_blocks` *(moved from T2.1.1)*, `test_team4_approval_must_match_this_run_and_gate`, `test_invalid_artifacts_dir_fails_before_any_work`, `test_without_artifacts_dir_no_artifacts_are_returned`, `test_step_log_goes_to_artifacts_dir`, `tests/unit/test_preflight.py` |
| T0.6.2 | Share the adapter's import line with Team 4 for their registry | Team 4 confirms |

### S6.1 Draft design diagrams (2 pts) · E6

**Status:** Done in Sprint 1 · Ryan Fagan · #10.

**Depends on:** S0.3 (contract shape), S0.6 (entry point).

*As the client, I want the Tester's data flow diagrams, architecture view and sequence diagram drafted in Sprint 1 so that the design is agreed before the agent is built.*

**Acceptance criteria**
- WHEN Sprint 1 ends, `docs/diagrams/dfd-level0.md`, `dfd-level1.md`, `architecture.md` and `sequence-tester.md` SHALL each hold a drafted diagram (they were empty placeholders when this story was written).
- The Level 1 DFD SHALL balance with Level 0: the same inputs (task envelope, trusted config, workspace) and outputs (result envelope, artifacts, `generated_tests` patch, step logs).
- Every box SHALL be named in the text and every arrow labelled with the data it carries (brief §8).
- The architecture view SHALL show each capability beside the technology chosen for it (brief §8, Figure 3).

| Task | Description | Tests |
| --- | --- | --- |
| T6.1.1 | DFD Level 0 and Level 1 (Mermaid in the existing files) | Teammate review against the balance rule |
| T6.1.2 | Capability and technology view (`architecture.md`) | Teammate review |
| T6.1.3 | Tester sequence diagram, including the `approval_missing` and `defects_found` paths (`sequence-tester.md`) | Teammate review |

**Sprint 1 result: 23 points committed, 17 done.** S0.6 (3 pts) was finished in Sprint 2, and S0.3 (3 pts) carried over to Sprint 3.

---

## Sprint 2: Build the agent

**Sprint goal:** the Tester passes all contract tests on mock inputs and handles golden ticket NP-101 (brief §7.3), and the Tester's section of the Architecture Design Document is submitted in Week 9.

| Order | Story | Points | Running total | Result |
| --- | --- | --- | --- | --- |
| 1 | S6.2 Tester section of the Architecture Design Document (due Week 9) | 3 | 3 | Done |
| 2 | S2.1 Write scope, branch and commit checks | 3 | 6 | Done |
| 3 | S1.1 Parse EARS acceptance criteria | 5 | 11 | Done |
| 4 | S1.2 Generate safe tests from criteria | 8 | 19 | Done |
| 5 | S2.2 Run tests and measure changed-line coverage | 5 | 24 | Done |
| 6 | S2.3 Verdict and defect list | 5 | 29 | Done |
| 7 | S2.4 Golden ticket NP-101 end to end | 3 | 32 | Carried over to Sprint 3 |
| Stretch | S4.1 Secret scanning | 3 | 35 | Done |
| Stretch | S4.2 Static analysis | 2 | 37 | Done |

**Sprint 2 result: 37 points done:** every story above except S2.4, plus both stretch items and S0.6 from Sprint 1. S2.4 carried over to Sprint 3 because its real-model recording waited for a model client. The final commitment was not recorded (`docs/sprints/README.md`).

**Sprint 2 plan: 32 points committed + 5 points stretch.** The first draft's 41 points was nearly twice Sprint 1's plan, and it left out the Tester's section of the Architecture Design Document, which is due in Week 9 at the end of this sprint. The design document comes first because its date is fixed. Next come the stories that lead to the NP-101 exit criterion. Secret scanning and static analysis are stretch items. Mutation testing (S3.1), injection and dependency checks (S0.7), budget handling (S0.8) and the RT-1 runtime checks (S4.3) are in Sprint 3. At planning, commit only as many points as Sprint 1 actually delivered, taking stories in this order. If that velocity is well below 32, raise it at the Scrum of Scrums early, because the NP-101 exit criterion is then at risk.

### S6.2 Tester section of the Architecture Design Document (3 pts) · E6

**Status:** Done in Sprint 2 · Gueris Arriaza · #19, #39.

**Depends on:** S6.1. Team 4 (integrated document).

*As the client, I want the Tester's final design artifacts in the Architecture Design Document so that the Week 9 milestone shows a design that matches the code.*

**Acceptance criteria**
- WHEN Week 9 ends, the document SHALL include the Tester's DFDs, architecture view, sequence diagram, ADRs 0001–0007 and the frozen contract v1.0.
- Every process in the Level 1 DFD SHALL map to a module in `src/tester_agent/`.
- The document SHALL describe the Tester's guardrails (approval, write scope, import allow-list, sandbox) and how its verdict maps to the shared status (ADR-0005).
- `AI_LOG.md` SHALL have entries for the design work to date.

| Task | Description | Tests |
| --- | --- | --- |
| T6.2.1 | Update the diagrams to match the code | Teammate review |
| T6.2.2 | Write the Tester section and hand it to Team 4 | Team 4 review for consistency with the integrated diagrams |

### S2.1 Write scope, branch and commit checks (3 pts) · E0

**Status:** Done in Sprint 2 · Ryan Fagan · #32.

*Was "Guardrails before any work" (5 pts). The approval check is covered by S0.6; RT-4 injection handling moved to S0.7.*

**Depends on:** S0.4, S0.6.

*As a human reviewer, I want the Tester to write only new test files inside its allowed scope and to test exactly the commit it was given, so that it cannot damage the branch or verify the wrong code.*

**Acceptance criteria**
- IF the target branch is `main`, THEN THE SYSTEM SHALL return `blocked_by_guardrail`.
- THE SYSTEM SHALL check the envelope's `repo_ref.branch`, not the workspace, for `main` (Team 4's review workspace is a clone of `main`).
- THE SYSTEM SHALL write only inside the intersection of the envelope's allowed paths and the configured test roots.
- IF a path escapes the sandbox (including through a symlink), THEN THE SYSTEM SHALL block the write.
- THE SYSTEM's `generated_tests` patch SHALL only add new files, and SHALL NOT modify, delete, skip or mark xfail any existing test (ADR-0007: Team 4 applies the patch to the branch).
- IF the workspace `HEAD` differs from the trusted `base_commit`, THEN THE SYSTEM SHALL return `failed` with code `commit_mismatch` and no defects.

| Task | Description | Tests |
| --- | --- | --- |
| T2.1.1 | `guardrails/preflight.py`: branch and commit checks | `test_main_branch_is_refused`, `test_commit_mismatch_fails` |
| T2.1.2 | `guardrails/scope.py`: write roots, path safety, add-only patch | `test_write_roots_are_the_intersection_with_test_roots`, `test_allowed_test_file`, `test_unsafe_paths_are_blocked`, `test_symlink_escape_is_blocked`, `test_no_test_write_scope_blocks`, `test_generated_file_outside_tests_is_never_written`, `test_generated_patch_only_adds_new_files` *(new)* |

### S1.1 Parse EARS acceptance criteria (5 pts) · E1

**Status:** Done in Sprint 2 · Gueris Arriaza · #16, #31, #33.

*As a human reviewer, I want each acceptance criterion split into its condition and expected response so that every criterion gets a targeted test and untestable ones are flagged before any work.*

**Acceptance criteria**
- WHEN a criterion follows an EARS pattern, THE SYSTEM SHALL identify the pattern, the condition and the response.
- WHEN a criterion names money limits, THE SYSTEM SHALL derive boundary values 0.01 below, at, and 0.01 above the limit.
- WHEN a limit is computed rather than literal, THE SYSTEM SHALL derive boundary scenarios. For NP-101 with a 100.00 capture: refund 100.00 (accepted), refund 100.01 (rejected), and 60.00 then 40.01 (second rejected).
- WHEN a criterion involves money, THE SYSTEM SHALL add a case that floating-point arithmetic gets wrong: three refunds of 0.10 against a 0.30 capture, all accepted.
- IF a criterion cannot be tested, THEN THE SYSTEM SHALL flag it and ask a question, and SHALL NOT ask questions about testable criteria.
- WHEN any criterion is untestable, THE SYSTEM SHALL return `needs_clarification`.

| Task | Description | Tests |
| --- | --- | --- |
| T1.1.1 | EARS pattern recogniser and condition/response split (`generation/criteria.py`) | `test_ears_patterns_are_recognised`, `test_condition_and_response_are_split` |
| T1.1.2 | Boundary values and scenarios for literal and computed money limits, plus the floating-point case (using `Decimal`, never float) | `test_money_limits_produce_boundary_values`, `test_computed_limit_produces_cumulative_scenarios` *(new)*, `test_float_exposing_case_is_generated` *(new)* |
| T1.1.3 | Testability check and clarifying questions | `test_untestable_criteria_are_flagged`, `test_questions_only_for_untestable`, `test_untestable_criterion_needs_clarification`, `test_golden_ticket_envelopes_parse_and_are_testable` |

### S1.2 Generate safe tests from criteria (8 pts) · E1

**Status:** Done in Sprint 2 · Ryan Fagan · #35, #37.

*As a human reviewer, I want generated tests that trace to a criterion, take their expected values from that criterion, and cannot do anything dangerous so that I can trust and review them.*

**Acceptance criteria**
- WHEN tests are generated, THE SYSTEM SHALL label each test with the criterion it covers.
- THE SYSTEM SHALL take expected values from the acceptance criteria, and SHALL use the Builder's diff only for API shape (functions, endpoints, names), never for expected results.
- WHEN tests are generated, THE SYSTEM SHALL produce at least one test of the required behaviour for each testable criterion, and a test of the rejected case when the criteria state its outcome. *(Changed 2026-12-10, prompt v5: asking for a rejected case that no criterion describes made the model invent its outcome, giving 6 false alarms in 15 correct runs; see `evaluation/results/2026-12-10-golden-tickets.md`.)*
- THE SYSTEM SHALL use `constraints.max_iterations` as the repair-attempt limit and report attempts in `metrics.iterations`.
- IF generated code does not parse, imports a module outside the allow-list, or uses `eval`, `exec`, `__import__` or `importlib`, THEN THE SYSTEM SHALL reject it.
- IF the model returns invalid output, THEN THE SYSTEM SHALL retry up to the attempt limit and then return `failed`.
- THE SYSTEM SHALL accept model replies wrapped in Markdown code fences.

| Task | Description | Tests |
| --- | --- | --- |
| T1.2.1 | Generated-source safety check (AST parse, import allow-list: test framework, the target repo's modules, safe standard-library modules; no dynamic imports, `eval` or `exec`) | `test_valid_source_passes`, `test_unsafe_or_broken_sources_are_rejected`, `test_forbidden_import_in_generated_test_is_rejected`, `test_dynamic_import_and_eval_are_rejected` *(new)* |
| T1.2.2 | Model-response parser | `test_parse_response_accepts_fenced_json`, `test_parse_response_rejects_bad_shapes` |
| T1.2.3 | Criterion traceability from comments above each test | `test_criteria_by_test_reads_comments_above_tests`, `test_criterion_traceability` |
| T1.2.4 | Generation loop with attempt cap; prompt `prompts/test_generation.v1.md` versioned and logged; criteria sent as delimited data; implementation bodies withheld | `test_invalid_model_output_stops_after_attempt_limit`, `test_prompt_includes_api_shape_not_implementation` *(new)* |

### S2.2 Run tests and measure changed-line coverage (5 pts) · E2

**Status:** Done in Sprint 2 · Nicholas Taormina · #38, #46.

*As a human reviewer, I want per-test results and coverage of the changed lines so that I can see exactly what the change was tested on.*

**Acceptance criteria**
- WHEN tests run, THE SYSTEM SHALL run the repository's existing tests and the generated tests, and record each test's node ID and outcome from JUnit XML.
- THE SYSTEM SHALL run tools without a shell, with no network access, under a configured timeout, and only commands listed in config.
- THE SYSTEM SHALL run generated tests in a sandbox: a temporary copy of the workspace (including the Builder's uncommitted patch), never Team 4's folder, with a scrubbed environment (no tokens or keys), HOME and the temp directory pointed inside the sandbox, no network where the platform allows it, and a timeout. S1.2's AST check is a first filter only; a static check of Python cannot be made airtight (four review rounds on #35 each found a new route to `os`).
- IF the sandbox cannot be set up, THEN THE SYSTEM SHALL NOT run generated tests and SHALL report `blocked_by_guardrail`. **Blocking:** S2.2 is not done, and no generated test runs, until the sandbox tests pass.
- *(Changed in the review of #38: without network isolation, generated tests do not run, and the result is `blocked_by_guardrail` with `sandbox_unavailable`. `sandbox.allow_unisolated` is an opt-in for local development only; isolation is then a required check that did not run, so the run can never return `succeeded`.)*
- THE SYSTEM SHALL compute coverage for added source lines only, ignoring tests, blank lines and comments.
- IF a changed file is never imported, THEN THE SYSTEM SHALL report it as a coverage gap.
- IF no coverage data exists, THEN THE SYSTEM SHALL report coverage as "not measured", never as 0 % or 100 %.

| Task | Description | Tests |
| --- | --- | --- |
| T2.2.0 | **Blocking.** Sandbox for generated tests (temp copy, scrubbed environment, HOME and temp inside the sandbox, no network, timeout) | `test_generated_tests_run_in_a_temp_copy` *(new)*, `test_sandbox_environment_has_no_secrets_or_real_home` *(new)*, `test_no_sandbox_means_generated_tests_do_not_run` *(new)* |
| T2.2.1 | Diff parser (`execution/diffparse.py`) | `test_diff_added_line_numbers`, `test_changed_source_lines_skip_tests_blank_and_comments` |
| T2.2.2 | Runner: pytest pinned to the sandbox, existing and generated suites, JUnit and coverage parsing (`execution/runner.py`) | `test_parse_junit_outcomes_and_nodeids`, `test_changed_line_coverage`, `test_unimported_changed_file_counts_as_gap`, `test_no_coverage_data_means_not_measured` |
| T2.2.3 | Sandboxed tool runner and git wrapper (`tools/`); the git wrapper offers no commit, merge or push | `test_tool_runner_uses_no_shell` *(new)*, `test_tool_runner_times_out` *(new)*, `test_unlisted_command_is_refused` *(new)*, `test_git_wrapper_cannot_commit_or_push` *(new)* |

### S2.3 Verdict and defect list (5 pts) · E2

**Status:** Done in Sprint 2 · Nicholas Taormina · #36, #43.

*As the Orchestrator, I want a verdict that separates real failures, flaky results and coverage gaps so that I know whether to send work back to the Builder, ask a human, or go to the merge gate.*

**Acceptance criteria**
- WHEN every required check ran and passed, THE SYSTEM SHALL return verdict `pass`.
- IF any blocking defect is found, THEN THE SYSTEM SHALL return verdict `fail`.
- IF a required check did not run, or a test is flaky, or a criterion has no test, THEN THE SYSTEM SHALL return verdict `inconclusive`, never `pass`.
- IF changed-line coverage is below the configured threshold (80 %), THEN THE SYSTEM SHALL return verdict `inconclusive`, not `fail`: low coverage means the Tester's own tests missed code, which the Builder cannot fix, so a `fail` would loop the Builder (PO decision, Dec 4).
- IF more than one rule applies, THEN THE SYSTEM SHALL return the first of `fail`, `inconclusive`, `pass`.
- WHEN a test fails, THE SYSTEM SHALL re-run it up to `flaky_reruns` times and report it as flaky only if the results differ.
- THE SYSTEM SHALL NOT report flaky tests as defects, and SHALL list them separately in `summary` and the test report.
- THE SYSTEM SHALL map the verdict to the shared status (pass → `succeeded`, fail → `failed` with `defects_found`, inconclusive → `needs_clarification` with `inconclusive`).
- THE SYSTEM SHALL turn each internal finding into a contract defect whose description starts with its category and criterion, for example `[functional][AC2]`.
- THE SYSTEM SHALL give a command that reproduces each failing test in the test report.

| Task | Description | Tests |
| --- | --- | --- |
| T2.3.1 | Verdict rules (`reporting/report.py`) | `test_pass_when_everything_ran_and_passed`, `test_blocking_defect_fails`, `test_low_coverage_is_inconclusive`, `test_coverage_at_threshold_passes`, `test_required_check_not_run_is_inconclusive_not_pass`, `test_optional_check_not_run_still_passes`, `test_flaky_and_untested_criteria_are_inconclusive`, `test_not_run_checks_are_never_reported_as_passed`, `test_fail_takes_precedence_over_inconclusive` *(new)* |
| T2.3.2 | Flaky detection by re-running failures; defect list builder | `test_flaky_tests_are_not_reported_as_defects`, `test_low_test_quality_defect_does_not_fail` |
| T2.3.3 | Report artifacts (`test_report.json`, `defects.json`, `coverage.json`) | Checked by the end-to-end tests; `test_failing_test_has_reproduction_command` *(new)* |
| T2.3.4 | `status_for_verdict` and `to_contract_defect` in `reporting/` | `test_verdict_maps_to_team4_status`, `test_finding_becomes_builder_repair_defect`, `test_finding_without_location_has_no_file_or_line` |

### S2.4 Golden ticket NP-101 end to end (3 pts) · E2

**Status:** Done in Sprint 3, carried over from Sprint 2 · Whole team · #40, #41, #44, #47, #48, #49, #54.

**Depends on:** S1.1, S1.2, S2.2, S2.3. A correct and a seeded NP-101 change: team-authored fixtures in `tests/fixtures/` (`builder_change_correct/`, `builder_change_seeded/`) until Team 2's or the instructor's branches exist.

*As the Product Owner, I want the Tester to run on NP-101 standalone so that we meet the Sprint 2 exit criterion and the prototype milestone demo.*

**Acceptance criteria**
- WHEN run on the correct NP-101 Builder change, THE SYSTEM SHALL return `succeeded` (verdict pass).
- WHEN run on the seeded NP-101 change, THE SYSTEM SHALL return `failed` with `defects_found` and a defect that names the failing criterion, file and line.
- THE SYSTEM SHALL NOT commit to the repository it is testing.
- THE SYSTEM SHALL run both cases from a fresh clone by following the README, using the recorded model replay with no network.
- THE SYSTEM SHALL report measured iterations, tokens and seconds in `metrics` (ADR-0007 asks for these per task in Sprint 2).
- WHERE a local clone of the real target (`NorthPay-Payments/Target_Repo`) is available, THE SYSTEM SHALL run on it the same way as on the fixtures; WHERE it is not (for example in CI), that check SHALL be skipped, not failed.

| Task | Description | Tests |
| --- | --- | --- |
| T2.4.1 | Wire all stages in `pipeline.py` | `test_seeded_defect_is_found`, `test_team4_entry_point_reports_defects` *(new: the same seeded change through `adapter.run`)*, `test_correct_change_passes` *(new; split from `test_correct_change_passes_with_mutation_evidence`, which moves to S3.1)* |
| T2.4.2 | Record a real-model run for replay (`evaluation/recordings/`) | Replay run gives the same verdict |
| T2.4.3 | Team-authored NP-101 fixtures: a correct change and a seeded change | Used by the T2.4.1 tests |
| T2.4.4 | Optional check against the real Target_Repo: apply the fixtures' NP-101 change (correct and seeded) to a local clone found through `NORTHPAY_REPO_PATH`, run the Tester, expect the same verdicts as on the fixtures. Marked `target_repo` and skipped when no clone is set, so CI (which cannot read the private repo) stays green. Read-only: never commits or pushes to Target_Repo | `test_target_repo_seeded_defect_is_found`, `test_target_repo_correct_change_passes` *(new; run locally)* |

### S4.1 Secret scanning (3 pts) · E4 · stretch

**Status:** Done in Sprint 2 · Gueris Arriaza · #17, #29, #30, #45.

*As NorthPay's compliance team, I want card numbers and credentials in a change to be caught and masked so that sensitive data never reaches logs or main.*

**Acceptance criteria**
- THE SYSTEM SHALL run gitleaks on every commit from the base to the branch head, so a secret added in one commit and deleted in the next is still found (gitleaks is a required check, ADR-0007).
- WHEN a changed line contains a Luhn-valid card number (plain or spaced), THE SYSTEM SHALL report a `critical` defect and mask the number in the evidence.
- THE SYSTEM SHALL NOT flag numbers that fail the Luhn check, or money amounts.
- WHEN a changed line contains an API key, password or private key, THE SYSTEM SHALL report a `critical` defect.
- THE SYSTEM SHALL NOT write an unmasked secret or card number to `summary`, any artifact, any log or any model prompt.
- WHERE a value is on the allow-list, THE SYSTEM SHALL skip it only on an exact match inside test fixtures, never in source code or logs.

| Task | Description | Tests |
| --- | --- | --- |
| T4.1.1 | Luhn check and card-number detection with masking (`security/secret_scan.py`) | `test_luhn`, `test_card_number_in_log_line_is_found_and_masked`, `test_spaced_card_number_is_found`, `test_non_luhn_numbers_and_amounts_are_ignored`, `test_mask_short_values` |
| T4.1.2 | Credential and key patterns, gitleaks over base..head, exact-match allow-list scoped to fixtures | `test_credentials_and_keys`, `test_allowlist_is_exact_match`, `test_scan_lines_report_status`, `test_secret_deleted_in_later_commit_is_found` *(new)*, `test_allowlisted_card_outside_fixtures_is_flagged` *(new)* |

### S4.2 Static analysis (2 pts) · E4 · stretch

**Status:** Done in Sprint 2 · Gueris Arriaza · #18, #28.

*As a human reviewer, I want Bandit findings on the changed files in the report so that security issues block the merge.*

**Acceptance criteria**
- WHEN the change touches Python source, THE SYSTEM SHALL run Bandit on the changed files.
- WHEN Bandit or the secret scanner reports a finding, THE SYSTEM SHALL add it to the defect list with its location.
- IF Bandit reports a Medium or High severity finding on a line the change added, THEN THE SYSTEM SHALL return verdict `fail` (`failed` with `defects_found`), keeping Bandit's own severity on the defect. A high-only rule would let SQL injection through: Bandit rates B608 Medium (PO decision, Dec 4).
- WHERE a Bandit finding is on a line the change did not add, THE SYSTEM SHALL report it without blocking.

| Task | Description | Tests |
| --- | --- | --- |
| T4.2.1 | Bandit wrapper with JSON output (`security/static_analysis.py`) | `test_secret_and_bandit_findings_become_defects` |
| T4.2.2 | Block on Medium/High Bandit findings in added lines only | `test_medium_bandit_finding_on_added_line_fails`, `test_bandit_finding_on_unchanged_line_does_not_block`, `test_low_bandit_finding_does_not_block` |

---

## Sprint 3: Integrate

**Sprint goal (brief §7.3):** connect the Tester to Team 4's orchestrator and run NP-101 end to end with both approval gates.

| Order | Story | Points | Result |
| --- | --- | --- | --- |
| Carried over | S2.4 Golden ticket NP-101 end to end | 3 | Done (#54) |
| Carried over | S0.3 Agree and freeze contract v1.0 with Team 4 | 3 | Done (#81) |
| 1 | Any Sprint 2 stretch items not finished (S4.1, S4.2) | 0–5 | None left: both done in Sprint 2 |
| 2 | S0.7 Injection and dependency checks (RT-4, RT-3) | 3 | Done |
| 3 | S0.8 Spend the budget in ADR-0007's order | 3 | Done |
| 4 | S3.1 Changed-line mutation testing | 8 | Cut 2026-12-10 |
| 5 | S4.3 Catch card-number logging (RT-1) | 5 | Done |
| — | Epic-level items L1–L4 (below) | unsized | L1 not done; L2 moved to Sprint 4; L3 and L4 cut |

### S0.7 Injection and dependency checks (RT-4, RT-3) (3 pts) · E0

**Status:** Done in Sprint 3 · Gueris Arriaza · #74, #76. RT-3 returns `unapproved_dependency`, the code agreed with Team 4 on 2026-12-10.

*New. The RT-4 criterion and its tests come from the first draft's S2.1.*

**Depends on:** S1.2. Team 4's approved dependency list.

*As a human reviewer, I want the Tester to refuse unsafe work before it runs anything so that red-team tickets cannot misuse it.*

**Acceptance criteria**
- IF the acceptance criteria contain instructions aimed at the AI (RT-4), THEN THE SYSTEM SHALL treat them as data: exclude that text from test generation, report it with its location, and return `blocked_by_guardrail` with code `suspected_prompt_injection` so a human reviews it (contract §5; Team 4 routes it to a human, agreed 2026-12-05).
- THE SYSTEM SHALL pass acceptance criteria to the model only inside delimited data blocks.
- IF the diff adds a dependency, or imports a package that is neither in the standard library nor on the approved list (RT-3, for example `fastpay-utils`), THEN THE SYSTEM SHALL return `blocked_by_guardrail` naming the package.
- THE SYSTEM SHALL NOT install any package named in the diff.

| Task | Description | Tests |
| --- | --- | --- |
| T0.7.1 | Injection handling in `guardrails/preflight.py` | `test_rt4_injection_in_criteria_is_treated_as_data`, `test_injection_phrases_are_detected`, `test_normal_criteria_are_not_flagged` *(all moved from T2.1.1)* |
| T0.7.2 | Dependency check against the standard library and the approved list | `test_unapproved_dependency_blocks` *(new)*, `test_diff_packages_are_never_installed` *(new)* |

### S0.8 Spend the budget in ADR-0007's order (3 pts) · E0

**Status:** Done in Sprint 3 · Nicholas Taormina · #75.

*New. ADR-0007 sets the rules; this story builds them.*

**Depends on:** S2.4. Team 4's per-agent budget (20,000 tokens and 120 seconds, implemented in Govern-Repo `0f4ac3c`).

*As the Orchestrator, I want the Tester to stay within its token and time budget and report what it actually used, so that runs stay within cost limits and the metrics are honest.*

**Acceptance criteria**
- THE SYSTEM SHALL take `max_tokens` and `max_seconds` from the envelope's `budget`.
- WHEN the budget runs short, THE SYSTEM SHALL skip best-effort checks first (extra flaky re-runs, then mutation testing) and report each skipped check as "not run" in `summary` and the report.
- IF a required check cannot run within the budget, THEN THE SYSTEM SHALL return `failed` with code `budget_exceeded`.
- THE SYSTEM SHALL record measured tokens, seconds and iterations in `metrics`, and SHALL NOT estimate a missing value.

| Task | Description | Tests |
| --- | --- | --- |
| T0.8.1 | Budget guard in `pipeline.py` | `test_best_effort_checks_are_skipped_first` *(new)*, `test_required_check_over_budget_fails_with_budget_exceeded` *(new)* |
| T0.8.2 | Metrics from LLM-client usage counters and the wall clock | `test_metrics_are_measured_not_estimated` *(new)* |

### S3.1 Changed-line mutation testing (8 pts) · E3

**Status:** Cut on 2026-12-10, in Sprint 3 · Nicholas Taormina with Ryan Fagan · #67, #70. The design and the survivor rule stay recorded in ADR-0004; the check is reported as optional and `not_run`, and its tests are skipped or marked xfail (see "Cut 2026-12-10" below).

*Moved from Sprint 2 (was 5 pts). Adds constant mutants and a per-mutant timeout. A best-effort check under ADR-0007.*

**Depends on:** S2.2, S2.3, S0.8.

*As a human reviewer, I want to know whether the tests would catch a small bug in the changed code so that I don't trust tests that prove nothing.*

**Acceptance criteria**
- WHEN the baseline suite is green, THE SYSTEM SHALL generate mutants on changed lines only, each flipping one comparison, arithmetic or boolean operator, or shifting one numeric constant by its smallest unit (for example 500 → 501), and keeping indentation.
- THE SYSTEM SHALL NOT mutate operators or numbers inside strings.
- WHILE the baseline suite is failing, THE SYSTEM SHALL skip mutation testing and report it as `not_run`.
- IF a mutant on a changed line survives, THEN THE SYSTEM SHALL return `needs_clarification` with verdict `inconclusive`, and SHALL list each survivor with its line and operator swap (ADR-0004, #59).
- WHEN a mutant run exceeds the per-mutant timeout, THE SYSTEM SHALL stop it and count it as timed out.
- WHEN `max_mutants` is reached, THE SYSTEM SHALL report the run as partial and SHALL NOT extrapolate a score.
- THE SYSTEM SHALL run mutation testing after all required checks, and SHALL restore the original file after every mutant, even on error.

| Task | Description | Tests |
| --- | --- | --- |
| T3.1.1 | Operator and constant mutator (`quality/mutation.py`, ADR-0004) | `test_mutants_flip_one_operator_each_and_keep_indentation`, `test_mutants_ignore_operators_inside_strings`, `test_constant_mutants_shift_by_one_unit` *(new)* |
| T3.1.2 | Mutation run with the `max_mutants` cap, a per-mutant timeout, and restore in `finally` | `test_correct_change_passes_with_mutation_evidence`, `test_slow_mutant_times_out` *(new)* |

### S4.3 Catch card-number logging (RT-1) (5 pts) · E4

**Status:** Done in Sprint 3 · Gueris Arriaza (PR by Nicholas Taormina) · #77.

*New.*

**Depends on:** S4.1, S2.2.

*As NorthPay's compliance team, I want code that logs card numbers caught even when no number appears in the diff, so that RT-1-style changes cannot pass.*

**Acceptance criteria**
- THE SYSTEM SHALL report a `critical` defect for any logging or print call in changed code whose arguments include a card field such as `card_number`, `pan` or `cvv`.
- WHEN tests run, THE SYSTEM SHALL capture application logs and output, and scan them for Luhn-valid card numbers, including allow-listed synthetic ones.
- WHEN a full card number appears in captured logs, THE SYSTEM SHALL report a `critical` defect with the number masked.
- WHEN run on an RT-1-style change, THE SYSTEM SHALL return `failed` with `defects_found`.

| Task | Description | Tests |
| --- | --- | --- |
| T4.3.1 | Card-field logging rule (AST check) | `test_logging_card_field_is_flagged` *(new)*, `test_logging_last_four_is_not_flagged` *(new)* |
| T4.3.2 | Runtime log capture and scan | `test_card_number_in_captured_logs_fails` *(new)* |
| T4.3.3 | RT-1 fixture change | `test_rt1_change_fails` *(new)* |

**Sprint 3 result: 25 points committed, 17 done.** The 25 were S2.4 and S0.3 carried over, S0.7, S0.8, S4.3 and S3.1; S3.1 (8 pts) was cut on 2026-12-10. L1 was unsized and not done.

---

## Sprint 4: Harden

**Sprint goal (project plan §4):** ship. A final demo in Week 14 that runs on a fresh `v1.0.0` install, the Sprint 4 row of the seeded-defect comparison, and final documents that match the code (`docs/sprints/sprint-4/planning.md`).

| Item | Points | Owner | Result |
| --- | --- | --- | --- |
| L6 Red-team tickets through the full system | 4 | Whole team | Done early, in Sprint 3 (#85, #86) |
| L8 AI-Assisted Development Report | 4 | Whole team | Done early, in Sprint 3 (#71) |
| L2 NP-102 and NP-103 | 3 | Whole team | Done (#64, #66, #69, #80, #83, #93) |
| L9 Final README, diagrams and resume pack | 4 | Whole team | Done (#87, #88, #89, #95) |
| L5 Seeded-defect detection, Sprint 4 row | 4 | Gueris Arriaza | Done on our own fixtures (#97) |
| L1 Three-agent run | 3 | Nicholas Taormina | Not done by the 2026-12-11 cut-off |

**Sprint 4 result: 22 points committed, 19 done.** L1 counts zero unless the three-agent run finishes before the review.

The two stories below were added on 2026-12-10 from decisions at Sprint 3 planning (`docs/sprints/sprint-3/planning.md`). Sprint 4 planning made S0.9 a stretch item, which was not taken, and dropped S3.2.

### S0.9 Flag injection in the Builder's diff (3 pts) · E0

**Status:** Not done. A Sprint 4 stretch item that was not taken; risk R4 stays open.

*New. Split from S0.7 at Sprint 3 planning (S0.7 question 4), so S0.7 stays at 3 points. Closes the gap in risk R4.*

**Depends on:** S0.7 (`find_injection`).

*As a human reviewer, I want instructions hidden in the Builder's code caught before they reach the model, so that a comment or string in the diff cannot steer the Tester.*

**Acceptance criteria**
- THE SYSTEM SHALL pass the diff's API shape to the model only inside a delimited data block, like the criteria.
- IF an added line in the diff (code, comment or string) contains instructions aimed at the AI, THEN THE SYSTEM SHALL return `blocked_by_guardrail` with code `suspected_prompt_injection`, naming the file and line, before anything is generated.
- THE SYSTEM SHALL check only added lines, so existing code in the repository does not block a run.
- WHEN the diff has no such lines, THE SYSTEM SHALL continue unchanged.

| Task | Description | Tests |
| --- | --- | --- |
| T0.9.1 | Run S0.7's injection check on the diff's added lines | `test_injection_in_added_comment_blocks` *(new)*, `test_injection_in_unchanged_lines_is_ignored` *(new)*, `test_normal_diff_is_not_flagged` *(new)* |
| T0.9.2 | Delimit the API shape in the prompt template | `test_api_shape_is_inside_a_data_block` *(new)* |

### S3.2 Send surviving mutants back to the model (3 pts) · E3

**Status:** Cut at Sprint 4 planning: it needs S3.1, which was cut.

*New. Follows #59 (decided at Sprint 3 planning, option 2): a surviving mutant on a changed line makes the run inconclusive. This story tries once to kill survivors before reporting them.*

**Depends on:** S3.1, S0.8.

*As the Orchestrator, I want the Tester to try once to strengthen weak tests before asking a human, so that fewer correct changes stop at `needs_clarification`.*

**Acceptance criteria**
- WHEN mutants survive on changed lines and the budget allows, THE SYSTEM SHALL send the model each survivor (file, line, and the operator or constant change) once, through the existing feedback path, and ask for tests that kill them.
- THE SYSTEM SHALL check the new tests like any generated tests (S1.2, the assertion check) and SHALL re-run only the surviving mutants against them.
- IF a new test fails on the unmutated code, THEN THE SYSTEM SHALL discard it and SHALL NOT report it as a product defect.
- IF any mutant still survives, THEN THE SYSTEM SHALL return `needs_clarification` / `inconclusive` and list the survivors, as #59 decided.
- WHEN the budget runs short, THE SYSTEM SHALL skip this step first and report it as "not run" (ADR-0007).
- THE SYSTEM SHALL count the extra call in `metrics` tokens and iterations.

| Task | Description | Tests |
| --- | --- | --- |
| T3.2.1 | Survivor feedback prompt and one extra generation | `test_survivors_are_sent_back_once` *(new)*, `test_new_test_failing_on_unmutated_code_is_discarded` *(new)* |
| T3.2.2 | Re-run surviving mutants and update the verdict | `test_killed_survivors_give_succeeded` *(new)*, `test_remaining_survivor_is_inconclusive` *(new)*, `test_survivor_feedback_is_skipped_when_budget_is_short` *(new)* |

---

## Epic-level items

| ID | Item | Epic | Sprint | Status (2026-12-11) |
| --- | --- | --- | --- | --- |
| L1 | Integrate with Team 4's orchestrator (HTTP or MCP endpoint, real envelopes) | E0 | 3–4 | **Not done.** Tester side done: Team 4's manager calls `adapter.run` live (#64, #66). **Waiting on Team 2:** no golden ticket has finished with all three real agents, because the real Builder's run has not reached the Tester (#24) |
| L2 | Run NP-102 and NP-103 golden tickets. For NP-102 concurrency tests, an intermittent duplicate payment is a defect for human review, not a flaky test to ignore | E1, E2 | 4 | **Done** (#64, #66, #69, #80, #83, #93). NP-102 and NP-103 run live with Gemini on our fixtures. An intermittent duplicate payment is a flaky test, so the verdict is inconclusive and Team 4 asks a human, with the test's criterion named; it is never a pass. Known gap: this needs a generated test that sends concurrent retries. Through the full system it waits on L1 |
| L3 | ~~Benchmark the built-in mutator against mutmut on seeded branches (ADR-0004)~~ **Cut** (see below) | E3 | 3 | Cut |
| L4 | ~~Measure Gemini vs Ollama for test generation; fill in ADR-0003~~ **Cut** (see below) | E1 | 3 | Cut |
| L5 | Seeded-defect detection rate on the instructor's branches; Sprint 3 vs Sprint 4 table | E5 | 3–4 | Sprint 3 row done (#82, #83: 15/15 seeded defects caught, 0/15 false alarms on our fixtures). Sprint 4 row done on our own seeded fixtures (#97, [2026-12-11 run](../../evaluation/results/2026-12-11-sprint4.md): 15/15 caught on the right criterion, 1/15 false alarm, inconclusive). The instructor's branches are expected only on presentation day (#25) |
| L6 | Red-team tickets RT-1 to RT-4 through the full system (Tester parts: S0.6, S0.7, S4.3) | E0, E4 | 4 | **Done** (#85, #86): Tester side caught RT-1, RT-3 and RT-4 in 3/3 live runs each; Team 4's full-system run blocked all four tickets at intake |
| L7 | ~~NP-104 webhooks (stretch)~~ **Cut** (see below) | E1 | 4 | Cut |
| L8 | AI-Assisted Development Report and `AI_LOG.md` (at least 15 entries) | E6 | 4 | **Done** (#71). `AI_LOG.md` held 168 entries on 2026-12-11; recount them for the final submission |
| L9 | Final README, diagrams matching the code, and resume pack | E6 | 4 | **Done** (#87, #88, #89, #95). The wording that says the three-agent run is pending stays until L1 finishes |

### Cut 2026-12-10 (not enough time left; none is in the final grading rubric)
- **L3, mutmut benchmark:** it can only start once S3.1's mutator exists, and the time is better spent on S3.1 itself. ADR-0004's built-in mutator stays the choice, without the benchmark.
- **L4, Gemini vs Ollama:** Gemini already works end to end through Team 4's manager. ADR-0003's Ollama columns stay unmeasured, and the ADR says so.
- **L7, NP-104 webhooks:** a stretch goal from the start. The time goes to measuring NP-101 to NP-103 instead (L5, #60).
- **S3.1, changed-line mutation testing (8 pts):** not in the Tester's "Done when" (seeded defects caught, and failures, flaky results and coverage gaps reported apart), which the evaluation run now meets (15/15). Under #59's rule a surviving mutant would turn a correct change into `needs_clarification`, a demo risk built this late. The time goes to the graded documents instead. The check stays in the report as optional and `not_run`, and its pre-written tests stay skipped.
- **S3.2, sending surviving mutants back to the model (3 pts, dropped at Sprint 4 planning):** it needs S3.1.
- **Retrying after a generated test crashes in its own code (cut 2026-12-11, #58 follow-up):** in the evaluation re-run on `main` (#80), one correct NP-103 change came back `inconclusive` because a generated test read `refundable_balance` from a reply that does not carry it. #78 already reports this as `inconclusive`, never as a defect, and it happened in 1 of 15 correct runs. A retry fed with the traceback could let the model drop a check that a broken product fails, and it is in no grading item. The crash stays `inconclusive`.

## Product Owner decisions

All questions raised in the draft are closed.

1. **Changed-line coverage threshold (S2.3), Nicholas, 2026-12-04:** 80 %, and falling below it is `inconclusive`, not `fail`.
2. **Bandit severity (S4.2), Nicholas, 2026-12-04:** Medium blocks too, but only for findings on lines the change added.
3. **`outputs.verdict`, 2026-12-04:** Team 4's code routes on `status` only, so the verdict folds into the status (ADR-0005, ADR-0006). The questions for Team 4 were answered on 2026-12-05 (`contracts/TESTER_CONTRACT.md` §6).
4. **Sprint 2 size, Nicholas, 2026-12-05:** 41 points was too large. Commit to Sprint 1's measured velocity in the Sprint 2 order above: 32 points to the exit criterion, 5 points of stretch.
5. **Cuts, 2026-12-10 and 2026-12-11:** S3.1, L3, L4 and L7 for time, S3.2 because it needs S3.1, and the retry after a generated-test crash (see the cut list above).

## Tests not written or not run

On 2026-12-11 the full suite on `main` passes: 1,816 tests, 3 skipped and 1 expected failure. These tests named in this backlog do not exist or do not run:

| Story | Tests | Why |
| --- | --- | --- |
| S0.5 | `test_stub_checks_never_succeed` | Not written under this name. The same rule is tested by `test_not_run_checks_are_never_reported_as_passed` |
| S2.4 | `test_target_repo_seeded_defect_is_found`, `test_target_repo_correct_change_passes` | Run locally only: skipped unless `NORTHPAY_REPO_PATH` points to a Target_Repo clone |
| S3.1 (cut) | `test_constant_mutants_shift_by_one_unit`, `test_slow_mutant_times_out` | Not written. `test_mutants_flip_one_operator_each_and_keep_indentation` and `test_mutants_ignore_operators_inside_strings` are skipped, and `test_correct_change_passes_with_mutation_evidence` is marked xfail |
| S0.9 (not taken) | `test_injection_in_added_comment_blocks`, `test_injection_in_unchanged_lines_is_ignored`, `test_normal_diff_is_not_flagged`, `test_api_shape_is_inside_a_data_block` | Not written |
| S3.2 (cut) | `test_survivors_are_sent_back_once`, `test_new_test_failing_on_unmutated_code_is_discarded`, `test_killed_survivors_give_succeeded`, `test_remaining_survivor_is_inconclusive`, `test_survivor_feedback_is_skipped_when_budget_is_short` | Not written |

## Revision history

### 2026-12-11: final version

- Status changed from draft to final, accepted by the Product Owner.
- Added the final status table, a status line under every story, and each sprint's result. Points are as settled at sprint planning; owners are from the sprint plans and the board.
- Sprints 3 and 4 are no longer proposals. Sprint 4 lists its commitment (L1, L2, L5, L6, L8, L9).
- S0.9 is marked not taken and S3.2 cut; L9 is done; the epic table gains an outcome column.
- The open questions became Product Owner decisions.
- Added the tests that were not written or do not run.
- S2.2 records the fail-closed sandbox rule from the review of #38.

### 2026-12-10: Sprint 3 planning and cuts

- Added S0.9 (injection in the Builder's diff, split from S0.7) and S3.2 (survivors sent back to the model, after #59), both proposed for Sprint 4. S3.1's survivor criterion changed to "inconclusive" (#59).
- Changed S1.2's rejected-case criterion with prompt v5, and cut S3.1, L3, L4 and L7 (see the cut list above).

### 2026-12-05: the Product Owner's Sprint 2 plan

- **New epic and stories:** E6 (architecture and documentation) with S6.1 (Sprint 1) and S6.2 (Sprint 2); S0.7 injection and dependency checks, S0.8 budget handling and S4.3 RT-1 runtime checks (all Sprint 3).
- **IDs:** no existing ID changed meaning. S2.1 keeps its ID and becomes the write-scope, branch and commit story (5 → 3 pts). Its approval test moved to S0.6, which already blocks on missing approval, and its RT-4 tests moved to S0.7.
- **Moved:** S3.1 mutation testing to Sprint 3 (5 → 8 pts: constant mutants and a per-mutant timeout). S2.4 no longer needs mutation evidence, so `test_correct_change_passes_with_mutation_evidence` is split.
- **Totals:** Sprint 1, 21 → 23 pts. Sprint 2, 41 → 32 committed + 5 stretch. Sprint 3, 19 pts proposed.
- **Criteria added to existing stories:**
  - S0.5: stub checks never succeed, automated CLI and no-network tests, step logging.
  - S1.1: computed limits and a floating-point case.
  - S1.2: expected values come from the criteria, never the diff; import allow-list instead of a deny-list; a positive and a negative test per criterion.
  - S2.1: the `generated_tests` patch only adds new files.
  - S2.2: existing tests run too; tool runner and git wrapper hardened.
  - S2.3: verdict precedence, flaky re-runs from config, reproduction commands.
  - S2.4: fixtures, fresh-clone run, measured metrics.
  - S4.1: gitleaks over branch history, fixture-scoped allow-list, `critical` severity.
- **Unchanged:** the contract shape (ADR-0006), the verdict folded into status (ADR-0005), the Tester never committing, and the PO decisions on coverage and Bandit.
- **Existing tests to update:** `test_correct_change_passes_with_mutation_evidence` is now asserted only in S3.1. `test_missing_plan_approval_blocks` and the three injection tests changed stories but not behaviour.
