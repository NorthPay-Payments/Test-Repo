# ADR-0007: Where Tester artifacts and generated tests go, and the Tester's budget

- **Status:** Accepted (Sprint 0). Team 4 agreed to all three requests on 2026-12-04, in the cross-team chat, including a budget of **20,000 tokens and 120 seconds** for the Tester. Implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05: `make_config()` passes `artifacts_dir`, the Tester's budget is 20,000 / 120, and the manager commits our `generated_tests` patch after scope and secret checks. The fallbacks below still apply if `artifacts_dir` is ever absent.
- **Date:** 2026-12-04

## Context
The brief (§4, Team 3 charter) says the Tester outputs **tests added to the branch, a test report (pass or fail, coverage), a defect list, and static analysis and secret scan results**. It is done when its report **clearly separates failures, flaky results, and gaps in coverage**.

ADR-0006 adopted Team 4's result envelope. Its `outputs` hold only `tests_run`, `defects` and `summary`, so everything else has to travel as `artifacts` (`{type, uri}`). Reading Team 4's `orchestrator.py` and `sandbox.py` (Govern-Repo, commit `b59e71e`) shows three problems:

1. **Artifacts are lost.** The Tester's `repo_path` is a throwaway clone (`sandbox.clone_workspace`). `orchestrator._run` deletes it in a `finally` block right after the Tester returns. Anything written inside it, including our reports, is gone before a human sees it. The Builder does not have this problem: its artifacts sit in the prepared repo, which lives for the whole run.
2. **Generated tests never reach the branch.** The same deletion removes the tests the Tester writes. Nothing in the run applies or commits them, so "tests added to the branch" is never met. ADR-0006 says the Tester never commits.
3. **The budget is far below the brief's example.** Team 4 gives every agent `BUDGET = {"max_tokens": 4000, "max_seconds": 60}`. The brief's own contract example (Appendix B) uses `60000` tokens and `300` seconds. The Tester has to generate tests with an LLM, run them, measure coverage, re-run failures to spot flaky tests, run mutation testing and run two scanners. We have not measured our usage yet (no pipeline code exists), but 4,000 tokens is unlikely to cover more than one small generation call per task (estimate, not measured).

Team 4 owns the shared schemas and the orchestrator, so each fix below is a request to them, and each has a Tester-side fallback if they say no.

## Options considered

### Artifacts
1. **Keep writing inside the workspace.** No change for anyone, but every report is lost. Rejected.
2. **Team 4 passes an `artifacts_dir` in trusted `config`.** A folder Team 4 owns that outlives the run. The Tester writes its files under `<artifacts_dir>/<run_id>/<task_id>/`, and each artifact `uri` is relative to `artifacts_dir`, the same layout the Builder already uses (`artifacts/run-0007/t-003/...`). One new key in `make_config()` and one `mkdir` for Team 4.
3. **Put everything in `summary`.** Works today, but `summary` is a single string. Coverage per file, flaky test lists and scan findings cannot be read or checked by a machine there.
4. **Write into the Builder's prepared repo.** It survives the run, but we are not given its path, and writing there would put reports into the feature branch's working tree.

### Generated tests
1. **The Tester commits to the branch.** Breaks ADR-0006 and the brief's separation of Builder and Tester. The Tester's workspace is not the branch anyway.
2. **The Tester returns its tests as a `generated_tests` patch artifact.** After a `succeeded` Tester result, Team 4 applies the patch to the prepared repo with the guardrails it already runs on the Builder's patch (`check_scope`, `secret_scan_patch`) and commits it on the feature branch before the merge gate. Team 4 already has `apply_patch`.
3. **The Builder commits the Tester's tests** on its next call. There is no next call after a `succeeded` Tester result, so this only works on the failure path.

### Budget
1. **Accept 4,000 tokens and 60 seconds.** Generation would have to be skipped or cut to one criterion.
2. **Ask Team 4 for a Tester budget sized to Target_Repo: 20,000 tokens and 120 seconds.** Below the brief's Appendix B example (60,000 / 300), because the target is a small standard-library app, and a smaller cap means a stuck Tester fails faster and a looping bug burns less free-tier quota. `call_agent` already takes `max_seconds` per call, so a per-agent budget is a small change.
3. **Either way, degrade in a fixed order** when the budget runs short, and report what was skipped.

## Decision
- **Artifacts: option 2.** We ask Team 4 for `config["artifacts_dir"]`. It comes from trusted config, never from the envelope, so a ticket cannot redirect our writes. The Tester rejects an `artifacts_dir` that is missing, relative or inside `repo_path`. `summary` also always carries the essentials (tests run, pass/fail counts, flaky count, changed-line coverage, scan results), because it is what Team 4 shows at the merge gate. **Fallback if Team 4 declines:** we return no artifacts, and `summary` carries everything.
- **Generated tests: option 2.** The Tester writes its tests in the workspace, runs them there, and returns them as a `generated_tests` artifact: a unified diff that touches only paths under both `tests/` and `constraints.allowed_paths`. The Tester still never commits. **Fallback if Team 4 declines:** the patch stays an artifact for the human at the merge gate. Because "tests added to the branch" is a required Tester output in the brief (§4), we do not accept the gap silently: we raise it with the instructor, who decides scope (brief, page 1), and list it as an open risk in the project plan until it is settled.
- **Budget: options 2 and 3.** We asked Team 4 for **20,000 tokens and 120 seconds** for the Tester, and they agreed. That fits our own estimate for Target_Repo, a small standard-library app (about 3,000–6,000 tokens per generation call, 2–3 calls per task; not measured). Whatever we get, the Tester spends it in this order and stops adding work when it runs out:
  1. **Required checks** (always run or the result is not `succeeded`): run the repo's existing tests and the generated tests, changed-line coverage, Bandit, gitleaks.
  2. **Best-effort checks** (skipped first when the budget is short): flaky re-runs beyond the first, mutation testing (ADR-0004).

  A skipped best-effort check is written as "not run" in `summary` and the report. It never counts as passed. If a required check cannot run within the budget, the result is `failed` with code `budget_exceeded`, as the contract already says.

## Consequences
- `TESTER_CONTRACT.md` gains `artifacts_dir` as a proposed config key and a `generated_tests` artifact type; the result schema's artifact types include `generated_tests`. Open questions 2, 3 and 4 now point to this ADR.
- The rule "a `succeeded` result includes `test_report` and `defect_list`" now holds only when `artifacts_dir` is given. `tests/contract/test_result_schema.py::test_success_requires_report_and_defect_list` keeps that as the default. `validate_result` takes `artifacts_required` (default `True`); the adapter passes `False` when Team 4's config has no `artifacts_dir`. `test_success_without_artifacts_dir_needs_no_artifacts` and the Team 4 entry-point test cover the fallback (stories S0.2 and S0.6).
- Team 4 is asked for three changes: `artifacts_dir` in `make_config()`, applying and committing `generated_tests` after a `succeeded` Tester result, and a per-agent budget. Each has a fallback above, so the Tester can be built before they answer.
- Splitting checks into required and best-effort means mutation testing can be absent from a `succeeded` result. Reviewers see "mutation testing: not run" in the summary rather than a missing line.
- The token figures here are not measured. Once the pipeline runs, we measure tokens and seconds per task on NP-101 to NP-103 (Sprint 2, with ADR-0003's provider comparison) and revisit the request.

## Update 2026-12-10: the generated_tests patch is now written (issue #65)
- Until this date the pipeline never wrote the `generated_tests` artifact, so Team 4's manager, which looks for it after a `succeeded` result, committed none of our tests. Found while checking how Team 4 handles our tests for #64.
- The Tester now writes `<artifacts_dir>/<run_id>/<task_id>/generated_tests.patch` after a **pass** only, when reports are on. It is a git-format diff that only adds new files, checked with `check_new_test_patch` before it is returned. If that check fails, the result is `failed` / `test_generation_failed`, never `succeeded` without the tests.
- When a generated test imports the Tester's request helper (`tests/tester_http.py`, #64), the helper goes in the same patch, so the committed tests can import it. It is the one file allowed that is not named `test_*.py` or `*_test.py`. It is left out when the repository already has a file of that name, for example one committed for an earlier task.
- Checked by applying the patch with `git apply` on a copy of the workspace with the Builder's change committed, and running Team 4's check command (`python -m unittest discover -s tests`).

## Update 2026-12-10: the budget is enforced (S0.8, issue #61)
- Until this date the Tester reported its tokens and seconds but never stopped itself; Team 4's manager enforced only the time, from outside. `budget.py` now enforces both limits from the envelope's `budget`, counted from the start of the run, with 5 s kept back to write the result (`FINISH_SECONDS`).
- **Required work fits or the run stops:** if no time is left to generate tests, to run the scans, or to run the tests and the first re-run of each failure, or if a run is cut short by the budget, the result is `failed` / `budget_exceeded`. So is a run that ends past either limit: no verdict, even a pass, is given past a hard limit.
- **Order:** the scans (Bandit, the changed-line secret scan) need nothing from the test run, so they now run before it. Only best-effort work is then left when time runs short.
- **Best-effort work is skipped first:** a re-run round beyond the first starts only if the slowest round so far still fits; a skipped round is a `flaky_reruns` check, `not_run` and not required, in the report and the summary. If mutation testing is built after all (S3.1 was cut on 2026-12-10), it uses the same rule.
- **Predictions are measured, not guessed:** a repair attempt is made only if the largest attempt so far, in tokens and in seconds, still fits. The first attempt has nothing to measure, so it always runs (cut to the time left), and a run that ends over `max_tokens` is then `budget_exceeded`.
- **Model calls:** a Gemini request's timeout is cut to the time left, and a retry whose wait alone would use up the budget stops with `budget_exceeded` instead of waiting.
- **Metrics:** tokens are the provider's own counts. A reply without one is counted in `LLMClient.unreported` and named in the summary; nothing is estimated. Attempts are the attempts made, seconds the wall clock.
- Not yet cut to the budget: the Gitleaks history scan and Bandit keep their own timeouts.
