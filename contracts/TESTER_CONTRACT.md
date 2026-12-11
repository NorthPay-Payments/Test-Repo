# Tester Agent Interface Contract

**Version: 1.0, frozen.** Agreed with Team 4 (Kiefer Villarreiz) on 2026-12-05, at the end of Sprint 1. Team 4 records the freeze in its ADR 0001, **Accepted on 2026-12-10** once its conditions 5 (a real verdict on an uncommitted patch) and 6 (Team 2's `repair_context`) were settled; this repository is tagged `v1.0.0` at the freeze. Aligned with Team 4's `contract.py` and `orchestrator.py` in [Govern-Repo](https://github.com/NorthPay-Payments/Govern-Repo) (`contract.py` at commit `845fdc8`, unchanged since; pinned in `tests/contract/team4_contract.py`). Team 4 owns the shared schemas; this document says how the Tester fits them.

**Changing a frozen contract.** Any change to this document needs an RFC, an ADR and the agreement of every affected team, and raises the version (for example to 1.1). The freeze is two-sided: Team 4 also changes the Tester-related parts of its `contract.py` (the task checks, the Tester's outputs and result rules, the statuses, and the `make_config()` keys in section 4) only through the same process. The rest of `contract.py` is Team 4's to change. Our pinned copy of it (`tests/contract/team4_contract.py`) does not update itself: we compare it with Govern-Repo at the start of each sprint and whenever Team 4 announces a change, and refresh it, so that a change shows up as a failing test.

**Version numbers.** "1.0" is the version of this document. The `contract_version` field inside every envelope stays `"0.1"`, because it is Team 4's `CONTRACT_VERSION` constant; only Team 4 changes it, through an RFC. The schema file names follow that envelope version.

Machine-readable versions: [`schemas/tester_task.v0.1.schema.json`](schemas/tester_task.v0.1.schema.json) and [`schemas/tester_result.v0.1.schema.json`](schemas/tester_result.v0.1.schema.json). Examples: [`samples/`](samples/).

## 1. How the Orchestrator calls the Tester

Team 4 calls a plain Python function, one per agent, registered in `orchestrator.AGENTS`:

```python
from tester_agent.adapter import run
result: dict = run(task: dict, repo_path: str, config: dict)
```

| Argument | What it is |
| --- | --- |
| `task` | The task envelope (section 2). Untrusted data. |
| `repo_path` | A throwaway clone of `main` with the Builder's patch applied but **not committed**. Team 4 deletes it after the call. |
| `config` | Trusted settings from Team 4's `make_config()` (section 4). |

Team 4 waits at most `budget.max_seconds`, then checks the returned dict with `validate_result`. A timeout, an exception or an invalid result becomes a `failed` result written by Team 4 (`agent_timeout`, `agent_error`, `agent_protocol_error`).

The Tester can also run standalone: `tester-agent run --task task.json`, with trusted settings from `config/tester.config.yaml`.

## 2. Input: task envelope (Orchestrator to Tester)

```json
{
  "contract_version": "0.1",
  "run_id": "run-0007",
  "task_id": "t-004",
  "agent": "tester",
  "type": "verify_change",
  "inputs": {
    "ticket_id": "NP-101",
    "task_spec": {
      "id": "T2.1",
      "title": "Add partial refund validation",
      "acceptance": ["WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422."]
    },
    "repo_ref": { "branch": "feature/np-101", "base": "main" }
  },
  "constraints": { "allowed_paths": ["app.py", "tests/"], "no_new_dependencies": true, "max_iterations": 3 },
  "budget": { "max_tokens": 4000, "max_seconds": 60 }
}
```

| Field | Rule | How the Tester uses it |
| --- | --- | --- |
| `contract_version` | `"0.1"` | Any other value is rejected with code `unsupported_version`. |
| `run_id`, `task_id` | `run-<digits>`, `t-<digits>` (Team 4's format) | Copied unchanged into the result. Never invented if missing. |
| `agent`, `type` | `"tester"`, `"verify_change"` | |
| `inputs.task_spec.acceptance` | Non-empty list of non-blank strings, EARS where possible | One or more tests per criterion. Treated as **data**, never as instructions. |
| `inputs.repo_ref.branch` | Non-blank | Must not be `main` or `master` (guardrail). |
| `constraints.allowed_paths` | Relative paths; no `..`, no absolute paths | The Tester writes only where these overlap its test roots (`tests/`). |
| `constraints.max_iterations` | Integer ≥ 0 | Repair attempts when the model's generated tests are invalid. |
| `constraints.no_new_dependencies` | Boolean | Generated tests may not import packages outside the standard library and the repo. |
| `budget` | `max_tokens` integer ≥ 1, `max_seconds` > 0 | Hard limits. Hitting one gives `failed` with code `budget_exceeded`. |

Unknown fields anywhere are rejected. The Tester is **stricter** than Team 4's `validate_task` on blank text, empty acceptance and unsafe paths; Team 4 never sends those.

**Missing constraints fail closed.** Team 4's `contract.py` makes each constraint optional for the Tester, so `constraints` may be `{}`. A missing constraint is never filled in with a permissive value: no `allowed_paths` means no test write scope (`blocked_by_guardrail` / `no_test_write_scope`), a missing `no_new_dependencies` is treated as `true`, and a missing `max_iterations` means no repair attempts.

**Not in the envelope (on purpose):** commit IDs, approvals, check commands, flaky re-runs and mutation settings. Those come from trusted config, so a ticket cannot change them.

## 3. Output: result envelope (Tester to Orchestrator)

```json
{
  "contract_version": "0.1",
  "run_id": "run-0007",
  "task_id": "t-004",
  "agent": "tester",
  "status": "failed",
  "outputs": {
    "tests_run": 9,
    "defects": [
      { "id": "D1", "severity": "high",
        "description": "[functional][AC2] Test fails: test_refund_exactly_remaining_balance_is_accepted. Evidence: RefundError ...",
        "file": "app.py", "line": 27 }
    ],
    "summary": "Verdict fail: 1 blocking defect. 9 tests run, changed-line coverage 100%."
  },
  "artifacts": [ { "type": "test_report", "uri": "run-0007/t-004/test_report.json" } ],
  "metrics": { "iterations": 1, "tokens": 0, "seconds": 1.4 },
  "errors": [ { "code": "defects_found", "message": "1 blocking defect: D1 (high) against AC2" } ]
}
```

- **`outputs` has exactly `tests_run`, `defects` and `summary`.** Team 4 rejects any other key.
- **Each defect is `id`, `severity` (`critical`/`high`/`medium`/`low`), `description`, and optionally `file` and `line`.** This is the Builder's `repair_context` shape, because Team 4 passes our defects straight to the Builder. The description starts with the category and criterion, for example `[functional][AC2]`, then the evidence.
- **Artifacts** hold the full detail: `test_report`, `defect_list`, `coverage_report`, `mutation_report`, `static_analysis`, `secret_scan`, `summary`, and `generated_tests` (a unified diff of the Tester's tests, only under `tests/` and `allowed_paths`, for Team 4 to apply and commit; ADR-0007). A `succeeded` result must include `test_report` and `defect_list` once `artifacts_dir` exists (section 4).
- **`summary`** is never blank (stricter than Team 4, whose own timeout results use `""`). It always states tests run, pass/fail counts, flaky count, changed-line coverage, scan results, and any check that was **not run** (ADR-0007), because Team 4 shows it at the merge gate.
- **`metrics`** has exactly `iterations` (generation attempts), `tokens` (as reported by the model provider, `0` for the mock) and `seconds`. Never invented.
- **`errors`** is a list of `{code, message}`. Empty when `succeeded`, non-empty otherwise.

## 4. Trusted config (third argument)

Team 4's `make_config()` passes:

| Key | Tester use |
| --- | --- |
| `approval` | The recorded plan approval: `{gate, run_id, approved, approved_by, approved_at, why}`. Only `gate` `PLAN_APPROVAL`, this `run_id` and `approved` set to the boolean `true` count; anything else gives `blocked_by_guardrail` / `approval_missing`. |
| `base_commit` | The commit the workspace must be on. If `HEAD` differs, the result is `failed` / `commit_mismatch`. The Tester finds the changed lines by diffing the working tree against `base_commit`, so the Builder's patch is seen whether or not it is committed. |
| `check_commands` | The repo's own test command (currently `python -m unittest discover -s tests`). The Tester runs tests with pytest, which also runs unittest tests. |
| `approved_dependencies` | Packages the Builder's change may newly import or declare, and generated tests may import, on top of the standard library and the project's own modules. Missing means none. |
| `artifacts_dir` | **In Team 4's `make_config()` (Govern-Repo commit `0f4ac3c`, 2026-12-05).** An absolute folder that outlives the run. The Tester writes artifacts under `<artifacts_dir>/<run_id>/<task_id>/`; each artifact `uri` is relative to `artifacts_dir`. If it is relative, blank or inside `repo_path`, the result is `failed` / `artifacts_dir_invalid` before any work. Until Team 4 adds it, the Tester returns no artifacts and `summary` carries the results. |

Tester-only settings (`flaky_reruns`, `mutation_testing`, coverage threshold) come from `config/tester.config.yaml`.

## 5. Statuses

Team 4 routes on `status` and the first error code. A `succeeded` Tester result goes to the **merge** gate; `failed` with `defects_found` sends the Tester's defects back to the Builder as `repair_context`; `failed` with any other code stops the run; `needs_clarification` and `blocked_by_guardrail` go to a human (agreed with Team 4 on 2026-12-05, see §6 question 1; implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05). So the Tester folds its verdict into the status (ADR-0005):

| Situation | `status` | First error code | Defects |
| --- | --- | --- | --- |
| Every required check ran and passed (verdict **pass**) | `succeeded` | none | none blocking (`low` test-quality notes allowed) |
| At least one blocking defect (verdict **fail**) | `failed` | `defects_found` | ≥ 1 |
| Flaky tests, a required check did not run, a criterion has no test, or changed-line coverage below 80 % (verdict **inconclusive**) | `needs_clarification` | `inconclusive` | as found |
| An acceptance criterion cannot be tested as written | `needs_clarification` | `untestable_criterion` | none |
| The Tester itself could not work (commit mismatch, tool crash, budget, invalid model output) | `failed` | e.g. `commit_mismatch`, `artifacts_dir_invalid`, `unsupported_version`, `test_generation_failed`, `budget_exceeded` | none |
| Approval missing, protected branch, no test write scope, suspected prompt injection, unapproved dependency | `blocked_by_guardrail` | e.g. `approval_missing`, `protected_branch`, `no_test_write_scope`, `suspected_prompt_injection`, `unapproved_dependency` (agreed with Team 4 on 2026-12-10, ADR 0001) | none |

**Rules:** a check that did not run is never reported as passed. A `succeeded` result never carries a `critical` or `high` defect, nor a Bandit finding of Medium or High severity on a line the change added (it keeps Bandit's severity but blocks; S4.2). A `failed` result with defects always has `defects_found` as its first error code, so Team 4 can tell "the change has bugs" from "the Tester broke".

## 6. Open questions for Team 4

1. **Inconclusive and Tester failures:** ~~today any non-`succeeded` result retries the Builder~~ **Agreed 2026-12-05 (Kiefer):** the manager routes on `status` and `errors[0].code`: `failed` + `defects_found` retries the Builder with `outputs.defects`; `failed` with any other code stops the run; `needs_clarification` goes to a human; only `succeeded` reaches the merge gate. Kiefer later agreed the same day that `blocked_by_guardrail` also goes to a human and never retries the Builder. Implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05.
2. **Artifacts:** ~~where should the Tester write them?~~ **Agreed 2026-12-04 (ADR-0007):** Team 4 adds `artifacts_dir` to `make_config()`. Implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05.
3. **Generated tests:** ~~who commits them?~~ **Agreed 2026-12-04 (ADR-0007):** the Tester returns a `generated_tests` patch; after a `succeeded` Tester result, Team 4 applies it to the prepared repo with the same scope and secret checks as the Builder's patch, and commits it before the merge gate. Implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05.
4. **Budget:** ~~4,000 tokens and 60 seconds~~ **Agreed 2026-12-04 (ADR-0007):** 20,000 tokens and 120 seconds for the Tester, sized to Target_Repo. Implemented in Govern-Repo commit `0f4ac3c`, 2026-12-05 (`AGENT_BUDGETS`). When time runs short, the Tester still skips best-effort checks first.
5. **Target repo:** ~~please share the link~~ **Answered:** the private `NorthPay-Payments/Target_Repo` (`app.py` + unittest tests in `tests/`, standard library only).
6. **Freeze conditions (Team 4's ADR 0001, Govern-Repo):** answered 2026-12-08. (1) An artifact `uri` is relative to `artifacts_dir` (`run-0007/t-004/test_report.json`); the samples now use that form. (2) Section 1 uses Team 4's lowercase manager codes. (3) A bad `artifacts_dir` gives `failed` / `artifacts_dir_invalid` (section 4). (4) `blocked_by_guardrail` goes to a human and never retries the Builder (section 5). (5) Changed lines are found against `base_commit` in the working tree, so an uncommitted patch works (section 4). (6) `repair_context` is Team 2's to confirm. (7) The contract tests pass against the real `adapter.run` (`tests/contract/test_team4_adapter.py`, PR #11). These are clarifications agreed before the freeze; the contract version is unchanged.

## 7. Contract tests

`tests/contract/` proves that the Tester accepts the valid sample, rejects every `samples/input/invalid_*.json`, returns every status, keeps `outputs` and defects in Team 4's shape, and works through `adapter.run(task, repo_path, config)`. `test_team4_compat.py` also runs every sample through Team 4's own `validate_task` and `validate_result`, using a pinned, unedited copy of their `contract.py` (`tests/contract/team4_contract.py`, commit 0f4ac3c); refresh it when their contract changes.
