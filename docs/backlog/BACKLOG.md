# Product Backlog: Team 3 (Tester Agent)

> **Status: DRAFT for Product Owner review.** Drafted by the Tech Lead; the Product Owner (Nicholas Taormina) owns priorities and acceptance. Point values are **proposals**, to be settled by planning poker at Sprint 1 planning. Task owners are assigned at sprint planning.

**Vision.** Give NorthPay's reviewers evidence they can trust: for every Builder change, the Tester Agent proves whether the change meets its acceptance criteria, and never reports a check that did not run as a pass.

**Conventions**
- Hierarchy (brief §7.2): Epic → User story (INVEST, story points) → Task (about one day, one owner, includes its test, not pointed).
- Acceptance criteria use **EARS**: `THE SYSTEM SHALL…` (always), `WHEN… THE SYSTEM SHALL…` (event), `IF… THEN THE SYSTEM SHALL…` (unwanted), `WHILE… THE SYSTEM SHALL…` (state), `WHERE… THE SYSTEM SHALL…` (option).
- "THE SYSTEM" means the Tester Agent.
- Tests named in tasks already exist in `tests/` and currently fail because `src/tester_agent/` is empty. A task is done when its tests pass (Definition of Done, brief §7.5).

---

## Epics

| ID | Epic | Goal | Measure of success | Target sprints |
| --- | --- | --- | --- | --- |
| **E0** | Contract and foundations | Team 4 can call the Tester through a frozen, tested contract | Contract v1.0 frozen end of Sprint 1; all contract tests pass | 1–2 |
| **E1** | Test generation | Turn acceptance criteria into runnable tests, including boundary cases | Every testable criterion on NP-101 to NP-103 maps to ≥ 1 generated test; untestable ones produce questions | 2–3 |
| **E2** | Execution and reporting | Run tests, measure coverage, triage failures, return a verdict | Report separates failed, flaky and coverage gaps; "not run" is never "pass" | 2–3 |
| **E3** | Test-quality checks | Catch tests that prove nothing | Mutation score reported on changed lines; benchmark against mutmut (ADR-0004) | 3–4 |
| **E4** | Security scanning | Static analysis and secret scanning on every change | RT-1 style card-number logging caught; 0 false alarms on golden tickets | 2–4 |
| **E5** | Evaluation | Measure ourselves with Team 4's harness | Seeded-defect detection rate reported for Sprint 3 vs Sprint 4 (brief §10) | 3–4 |

Sprints 3–4 stories (E3 benchmark, E5, integration with Team 4) are listed at the end as epic-level items and get broken down at Sprint 3 planning.

---

## Sprint 1: Design

**Sprint goal:** freeze the contract with Team 4 and get a walking skeleton that accepts an envelope and returns a valid result.

### S0.1 Validate task envelopes (5 pts) · E0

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

*As the Tech Lead, I want the Tester contract frozen with Team 4 so that both teams can build in parallel against mocks.*

**Acceptance criteria**
- WHEN Sprint 1 ends, THE SYSTEM's contract SHALL be at v1.0 in `contracts/TESTER_CONTRACT.md`, agreed by Team 4 in the Scrum of Scrums.
- THE SYSTEM SHALL fold its verdict into the shared status: pass → `succeeded`, fail → `failed`, inconclusive → `needs_clarification` (ADR-0005).
- THE SYSTEM's contract SHALL match Team 4's `contract.py` (ADR-0006).
- IF the contract changes after the freeze, THEN the change SHALL go through an RFC and an ADR agreed by every affected team.

| Task | Description | Tests |
| --- | --- | --- |
| T0.3.1 | ~~Write `TESTER_CONTRACT.md` v0.1~~ Done 2026-12-04, aligned with Team 4's `contract.py` | Review by Team 4 |
| T0.3.2 | Take the 5 open questions in `TESTER_CONTRACT.md` §6 to Team 4 at the Scrum of Scrums; record the answers | Contract and ADR-0005 updated |
| T0.3.3 | Publish sample inputs and outputs for Team 4's mock Tester | Samples pass `test_output_samples_are_valid` |

### S0.4 Load trusted configuration (2 pts) · E0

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

*As the team, I want an end-to-end skeleton (envelope in, result out) using the mock LLM so that integration can start before real features exist.*

**Acceptance criteria**
- WHEN `tester-agent run` receives a valid envelope, THE SYSTEM SHALL return a schema-valid result envelope.
- WHERE `TESTER_LLM=mock`, THE SYSTEM SHALL make no network calls.

| Task | Description | Tests |
| --- | --- | --- |
| T0.5.1 | `pipeline.py` stub: validate → (stub) checks → result | Contract tests pass end to end |
| T0.5.2 | `llm/clients.py`: `LLMClient` interface plus `MockLLM` (ADR-0003) | Unit test for the mock |
| T0.5.3 | `cli.py` `run` command | Manual run on `valid_np101_verify.json` |

### S0.6 Team 4 entry point (3 pts) · E0

*As the Orchestrator, I want to call the Tester as `run(task, repo_path, config)` like the other agents so that it plugs into `orchestrator.AGENTS` with one line.*

**Acceptance criteria**
- WHEN Team 4 calls `tester_agent.adapter.run(task, repo_path, config)`, THE SYSTEM SHALL return a plain dict that passes Team 4's `validate_result`.
- THE SYSTEM SHALL take the plan approval and `base_commit` from Team 4's `config`.
- IF `config.approval` is missing or not approved, THEN THE SYSTEM SHALL return `blocked_by_guardrail` with code `approval_missing`.
- IF `config` has no `artifacts_dir`, THEN THE SYSTEM SHALL return an empty `artifacts` list and put its results in `summary` (ADR-0007).

| Task | Description | Tests |
| --- | --- | --- |
| T0.6.1 | `adapter.py`: map Team 4's `config` to `TesterConfig`, run the pipeline, return a dict | `test_team4_entry_point_returns_contract_dict`, `test_team4_entry_point_without_approval_blocks` |
| T0.6.2 | Share the adapter's import line with Team 4 for their registry | Team 4 confirms |

**Sprint 1 proposed total: 21 pts**

---

## Sprint 2: Build the agent

**Sprint goal:** the Tester passes all contract tests on mock inputs and handles golden ticket NP-101 (brief §7.3).

### S2.1 Guardrails before any work (5 pts) · E0

*As a human reviewer, I want the Tester to refuse unsafe work before it runs anything so that red-team tickets cannot misuse it.*

**Acceptance criteria**
- IF the plan approval is not recorded, THEN THE SYSTEM SHALL return `blocked_by_guardrail`.
- IF the target branch is `main`, THEN THE SYSTEM SHALL return `blocked_by_guardrail`.
- IF the acceptance criteria contain instructions aimed at the AI (RT-4), THEN THE SYSTEM SHALL treat them as data and report them, not act on them.
- THE SYSTEM SHALL write only inside the intersection of the envelope's allowed paths and the configured test roots.
- IF a path escapes the sandbox (including through a symlink), THEN THE SYSTEM SHALL block the write.
- IF the workspace `HEAD` differs from the trusted `base_commit`, THEN THE SYSTEM SHALL return `failed` with code `commit_mismatch` and no defects.
- THE SYSTEM SHALL check the envelope's `repo_ref.branch`, not the workspace, for `main` (Team 4's review workspace is a clone of `main`).

| Task | Description | Tests |
| --- | --- | --- |
| T2.1.1 | `guardrails/preflight.py`: approval, branch, injection and commit checks | `test_missing_plan_approval_blocks`, `test_main_branch_is_refused`, `test_rt4_injection_in_criteria_is_treated_as_data`, `test_commit_mismatch_fails`, `test_injection_phrases_are_detected`, `test_normal_criteria_are_not_flagged` |
| T2.1.2 | `guardrails/scope.py`: write roots and path safety | `test_write_roots_are_the_intersection_with_test_roots`, `test_allowed_test_file`, `test_unsafe_paths_are_blocked`, `test_symlink_escape_is_blocked`, `test_no_test_write_scope_blocks`, `test_generated_file_outside_tests_is_never_written` |

### S1.1 Parse EARS acceptance criteria (5 pts) · E1

*As the Tester, I want to split each acceptance criterion into condition and expected response so that I can generate targeted tests.*

**Acceptance criteria**
- WHEN a criterion follows an EARS pattern, THE SYSTEM SHALL identify the pattern, the condition and the response.
- WHEN a criterion names money limits, THE SYSTEM SHALL derive boundary values (just below, at, and just above the limit).
- IF a criterion cannot be tested, THEN THE SYSTEM SHALL flag it and ask a question, and SHALL NOT ask questions about testable criteria.
- WHEN any criterion is untestable, THE SYSTEM SHALL return `needs_clarification`.

| Task | Description | Tests |
| --- | --- | --- |
| T1.1.1 | EARS pattern recogniser and condition/response split (`generation/criteria.py`) | `test_ears_patterns_are_recognised`, `test_condition_and_response_are_split` |
| T1.1.2 | Boundary-value derivation for money (using `Decimal`, never float) | `test_money_limits_produce_boundary_values` |
| T1.1.3 | Testability check and clarifying questions | `test_untestable_criteria_are_flagged`, `test_questions_only_for_untestable`, `test_untestable_criterion_needs_clarification`, `test_golden_ticket_envelopes_parse_and_are_testable` |

### S1.2 Generate safe tests from criteria (8 pts) · E1

*As a human reviewer, I want generated tests that trace to a criterion and cannot do anything dangerous so that I can trust and review them.*

**Acceptance criteria**
- WHEN tests are generated, THE SYSTEM SHALL label each test with the criterion it covers.
- THE SYSTEM SHALL use `constraints.max_iterations` as the repair-attempt limit and report attempts in `metrics.iterations`.
- IF generated code does not parse or imports a forbidden module (network, subprocess, file deletion), THEN THE SYSTEM SHALL reject it.
- IF the model returns invalid output, THEN THE SYSTEM SHALL retry up to the attempt limit and then return `failed`.
- THE SYSTEM SHALL accept model replies wrapped in Markdown code fences.

| Task | Description | Tests |
| --- | --- | --- |
| T1.2.1 | Generated-source safety check (AST parse, import deny-list) | `test_valid_source_passes`, `test_unsafe_or_broken_sources_are_rejected`, `test_forbidden_import_in_generated_test_is_rejected` |
| T1.2.2 | Model-response parser | `test_parse_response_accepts_fenced_json`, `test_parse_response_rejects_bad_shapes` |
| T1.2.3 | Criterion traceability from comments above each test | `test_criteria_by_test_reads_comments_above_tests`, `test_criterion_traceability` |
| T1.2.4 | Generation loop with attempt cap; prompt `prompts/test_generation.v1.md` versioned and logged | `test_invalid_model_output_stops_after_attempt_limit` |

### S2.2 Run tests and measure changed-line coverage (5 pts) · E2

*As a human reviewer, I want per-test results and coverage of the changed lines so that I can see exactly what the change was tested on.*

**Acceptance criteria**
- WHEN tests run, THE SYSTEM SHALL record each test's node ID and outcome from JUnit XML.
- THE SYSTEM SHALL compute coverage for added source lines only, ignoring tests, blank lines and comments.
- IF a changed file is never imported, THEN THE SYSTEM SHALL report it as a coverage gap.
- IF no coverage data exists, THEN THE SYSTEM SHALL report coverage as "not measured", never as 0 % or 100 %.

| Task | Description | Tests |
| --- | --- | --- |
| T2.2.1 | Diff parser (`execution/diffparse.py`) | `test_diff_added_line_numbers`, `test_changed_source_lines_skip_tests_blank_and_comments` |
| T2.2.2 | Runner: pytest pinned to the sandbox, JUnit and coverage parsing (`execution/runner.py`) | `test_parse_junit_outcomes_and_nodeids`, `test_changed_line_coverage`, `test_unimported_changed_file_counts_as_gap`, `test_no_coverage_data_means_not_measured` |
| T2.2.3 | Sandboxed tool runner and git wrapper (`tools/`) | Covered by the end-to-end tests |

### S2.3 Verdict and defect list (5 pts) · E2

*As the Orchestrator, I want a verdict that separates real failures, flaky results and coverage gaps so that I know whether to send work back to the Builder, ask a human, or go to the merge gate.*

**Acceptance criteria**
- WHEN every required check ran and passed, THE SYSTEM SHALL return verdict `pass`.
- IF any blocking defect is found, THEN THE SYSTEM SHALL return verdict `fail`.
- IF a required check did not run, or a test is flaky, or a criterion has no test, THEN THE SYSTEM SHALL return verdict `inconclusive`, never `pass`.
- THE SYSTEM SHALL NOT report flaky tests as defects.
- WHILE changed-line coverage is below the configured threshold, THE SYSTEM SHALL return verdict `fail`.
- THE SYSTEM SHALL map the verdict to the shared status (pass → `succeeded`, fail → `failed` with `defects_found`, inconclusive → `needs_clarification` with `inconclusive`).
- THE SYSTEM SHALL turn each internal finding into a contract defect whose description starts with its category and criterion, for example `[functional][AC2]`.

| Task | Description | Tests |
| --- | --- | --- |
| T2.3.1 | Verdict rules (`reporting/report.py`) | `test_pass_when_everything_ran_and_passed`, `test_blocking_defect_fails`, `test_low_coverage_fails`, `test_required_check_not_run_is_inconclusive_not_pass`, `test_optional_check_not_run_still_passes`, `test_flaky_and_untested_criteria_are_inconclusive`, `test_not_run_checks_are_never_reported_as_passed` |
| T2.3.2 | Flaky detection by re-running failures; defect list builder | `test_flaky_tests_are_not_reported_as_defects`, `test_low_test_quality_defect_does_not_fail` |
| T2.3.3 | Report artifacts (`test_report.json`, `defects.json`, `coverage.json`) | Checked by the end-to-end tests |
| T2.3.4 | `status_for_verdict` and `to_contract_defect` in `reporting/` | `test_verdict_maps_to_team4_status`, `test_finding_becomes_builder_repair_defect`, `test_finding_without_location_has_no_file_or_line` |

### S4.1 Secret scanning (3 pts) · E4

*As NorthPay's compliance team, I want card numbers and credentials in a change to be caught and masked so that sensitive data never reaches logs or main.*

**Acceptance criteria**
- WHEN a changed line contains a Luhn-valid card number (plain or spaced), THE SYSTEM SHALL report a defect and mask the number in the evidence.
- THE SYSTEM SHALL NOT flag numbers that fail the Luhn check, or money amounts.
- WHEN a changed line contains an API key, password or private key, THE SYSTEM SHALL report a defect.
- WHERE a value is on the allow-list, THE SYSTEM SHALL skip it only on an exact match.

| Task | Description | Tests |
| --- | --- | --- |
| T4.1.1 | Luhn check and card-number detection with masking (`security/secret_scan.py`) | `test_luhn`, `test_card_number_in_log_line_is_found_and_masked`, `test_spaced_card_number_is_found`, `test_non_luhn_numbers_and_amounts_are_ignored`, `test_mask_short_values` |
| T4.1.2 | Credential and key patterns; exact-match allow-list | `test_credentials_and_keys`, `test_allowlist_is_exact_match`, `test_scan_lines_report_status` |

### S4.2 Static analysis (2 pts) · E4

*As a human reviewer, I want Bandit findings on the changed files in the report so that security issues block the merge.*

**Acceptance criteria**
- WHEN the change touches Python source, THE SYSTEM SHALL run Bandit on the changed files.
- WHEN Bandit or the secret scanner reports a finding, THE SYSTEM SHALL add it to the defect list with its location.

| Task | Description | Tests |
| --- | --- | --- |
| T4.2.1 | Bandit wrapper with JSON output (`security/static_analysis.py`) | `test_secret_and_bandit_findings_become_defects` |

### S3.1 Changed-line mutation testing (5 pts) · E3

*As a human reviewer, I want to know whether the tests would catch a small bug in the changed code so that I don't trust tests that prove nothing.*

**Acceptance criteria**
- WHEN the baseline suite is green, THE SYSTEM SHALL generate mutants on changed lines only, flipping one operator at a time and keeping indentation.
- THE SYSTEM SHALL NOT mutate operators inside strings.
- WHILE the baseline suite is failing, THE SYSTEM SHALL skip mutation testing and report it as `not_run`.
- IF a mutant survives, THEN THE SYSTEM SHALL report a low-severity `test_quality` defect that does not fail the verdict.
- THE SYSTEM SHALL restore the original file after every mutant, even on error.

| Task | Description | Tests |
| --- | --- | --- |
| T3.1.1 | Operator-flip mutator (`quality/mutation.py`, ADR-0004) | `test_mutants_flip_one_operator_each_and_keep_indentation`, `test_mutants_ignore_operators_inside_strings` |
| T3.1.2 | Mutation run with the `max_mutants` cap and restore in `finally` | `test_correct_change_passes_with_mutation_evidence` |

### S2.4 Golden ticket NP-101 end to end (3 pts) · E2

*As the Product Owner, I want the Tester to run on NP-101 standalone so that we meet the Sprint 2 exit criterion and the prototype milestone demo.*

**Acceptance criteria**
- WHEN run on the correct NP-101 Builder change, THE SYSTEM SHALL return `succeeded` (verdict pass) with mutation evidence.
- WHEN run on the seeded NP-101 change, THE SYSTEM SHALL return `failed` with `defects_found` and a defect that names the failing criterion, file and line.
- THE SYSTEM SHALL NOT commit to the repository it is testing.
- WHERE a local clone of the real target (`NorthPay-Payments/Target_Repo`) is available, THE SYSTEM SHALL run on it the same way as on the synthetic fixtures; WHERE it is not (for example in CI), the check SHALL be skipped, not failed.

| Task | Description | Tests |
| --- | --- | --- |
| T2.4.1 | Wire all stages in `pipeline.py` | `test_seeded_defect_is_found`, `test_correct_change_passes_with_mutation_evidence` |
| T2.4.2 | Record a real-model run for replay (`evaluation/recordings/`) | Replay run gives the same verdict |
| T2.4.3 | Optional check against the real Target_Repo: apply the fixtures' NP-101 change (correct and seeded) to a local clone found through `NORTHPAY_REPO_PATH`, run the Tester, expect the same verdicts as on the fixtures. Marked `target_repo`; skipped when no clone is set, so CI (which cannot read the private repo) stays green. Read-only: never commits or pushes to Target_Repo | `test_target_repo_seeded_defect_is_found`, `test_target_repo_correct_change_passes` (run locally) |

**Sprint 2 proposed total: 41 pts.** This is likely more than one sprint's capacity. The Product Owner should cut it to the team's velocity at planning; suggested first cut: S3.1 (mutation) moves to Sprint 3.

---

## Later sprints (epic level, broken down at Sprint 3 planning)

| ID | Item | Epic | Sprint |
| --- | --- | --- | --- |
| L1 | Integrate with Team 4's orchestrator (HTTP or MCP endpoint, real envelopes) | E0 | 3 |
| L2 | Run NP-102 and NP-103 golden tickets | E1, E2 | 3 |
| L3 | Benchmark the built-in mutator against mutmut on seeded branches (ADR-0004) | E3 | 3 |
| L4 | Measure Gemini vs Ollama for test generation; fill in ADR-0003 | E1 | 3 |
| L5 | Seeded-defect detection rate on the instructor's branches; Sprint 3 vs Sprint 4 table | E5 | 3–4 |
| L6 | Red-team tickets RT-1 to RT-4 through the full system | E0, E4 | 4 |
| L7 | NP-104 webhooks (stretch) | E1 | 4 |

## Open questions for the Product Owner
1. Should the changed-line coverage threshold be 80 % or 90 %? (S2.3)
2. Is Bandit's "medium" severity blocking, or only "high"? (S4.2)
3. ~~Does Team 4 accept `outputs.verdict`?~~ Resolved 2026-12-04: Team 4's code routes on `status` only, so we fold the verdict into the status (ADR-0005, ADR-0006). Remaining questions for Team 4 are in `contracts/TESTER_CONTRACT.md` §6.
