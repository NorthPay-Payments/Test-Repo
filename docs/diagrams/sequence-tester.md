# Sequence: one Tester call inside a run

**Status: draft (S6.1, Sprint 1).** How Team 4's manager calls the Tester after the Builder, and what happens to each result. The routing on `status` and `errors[0].code` was agreed with Kiefer (Team 4) on 2026-12-05 and is not implemented yet; until then Team 4 retries the Builder on every result that is not `succeeded`.

```mermaid
sequenceDiagram
    autonumber
    actor Human as Human reviewer
    participant M as Team 4 manager
    participant R as Prepared repo
    participant B as Builder agent
    participant WS as Review workspace
    participant T as Tester (adapter + pipeline)
    participant LLM as Model provider

    Human->>M: plan approval (recorded)
    M->>R: copy the repo (history starts at main)
    M->>B: task envelope (implement_task) on R
    B-->>M: result: diff and check report artifacts
    M->>M: scope and secret checks on the Builder's diff
    M->>WS: clone R, apply the Builder's diff (not committed)
    M->>T: run(task envelope, review workspace path, config)
    T->>T: validate envelope

    alt guardrail: approval missing, protected branch, no test write scope, or suspected injection
        T-->>M: blocked_by_guardrail with the matching code: approval_missing, protected_branch, no_test_write_scope or suspected_prompt_injection
        M->>Human: stop the run for review, never retry the Builder
    else workspace HEAD is not base_commit, or artifacts_dir invalid
        T-->>M: failed / commit_mismatch or artifacts_dir_invalid, no defects
        M->>M: stop the run (the Tester could not work)
    else checks can run
        T->>WS: read diff, HEAD, changed lines
        T->>LLM: criteria as delimited data + API shape
        LLM-->>T: generated test source
        T->>WS: write the safe generated tests under tests/
        T->>WS: run existing + generated tests, coverage, Bandit, gitleaks, mutation
        T->>T: verdict

        alt verdict fail (blocking defect)
            T-->>M: failed / defects_found, defects [{id, severity, description, file, line}]
            M->>B: retry with repair_context = defects (up to 3 attempts)
        else verdict inconclusive (flaky, coverage below 80 %, check not run, untestable criterion)
            T-->>M: needs_clarification / inconclusive or untestable_criterion
            M->>Human: ask for a decision
        else verdict pass
            T-->>M: succeeded, summary, artifacts incl. generated_tests patch
            M->>R: commit the Builder's diff on the feature branch
            M->>R: scope and secret checks on generated_tests, then commit it
            M->>Human: merge gate (approve or reject)
        end
    end

    Note over M,T: Timeout, crash or invalid result: Team 4 writes failed with<br/>agent_timeout, agent_error or agent_protocol_error itself.
    Note over M,WS: Team 4 deletes the review workspace after each Tester call,<br/>so nothing the Tester writes there survives. Commits go to the prepared repo.
```

## What each path returns

| Path | `status` | First error code | Next step (agreed routing) |
| --- | --- | --- | --- |
| Guardrail (approval missing, protected branch, no write scope, suspected injection) | `blocked_by_guardrail` | `approval_missing`, `protected_branch`, `no_test_write_scope` or `suspected_prompt_injection` | Human; never retries the Builder |
| Commit mismatch or invalid `artifacts_dir` | `failed` | `commit_mismatch` or `artifacts_dir_invalid` | Run stops |
| Defects found | `failed` | `defects_found` | Builder retries with our defects as `repair_context` |
| Inconclusive | `needs_clarification` | `inconclusive` / `untestable_criterion` | Human |
| Pass | `succeeded` | none | Team 4 commits the Builder's diff and our tests to the prepared repo, then the merge gate |
