# Sequence: one Tester call inside a run

**Status: draft (S6.1, Sprint 1).** How Team 4's manager calls the Tester after the Builder, and what happens to each result. The routing on `status` and `errors[0].code` was agreed with Kiefer (Team 4) on 2026-12-05 and is not implemented yet; until then Team 4 retries the Builder on every result that is not `succeeded`.

```mermaid
sequenceDiagram
    autonumber
    actor Human as Human reviewer
    participant M as Team 4 manager
    participant B as Builder agent
    participant T as Tester (adapter + pipeline)
    participant LLM as Model provider
    participant WS as Review workspace

    Human->>M: plan approval (recorded)
    M->>B: task envelope (implement_task)
    B-->>M: result: branch, commit, diff
    M->>WS: clone main, apply Builder patch (not committed)
    M->>T: run(task envelope, repo_path, config)
    T->>T: 1 validate envelope

    alt approval missing (or protected branch, no write scope, suspected injection)
        T-->>M: blocked_by_guardrail / approval_missing, no defects
        M->>Human: stop the run for review (routing asked 2026-12-05, not yet agreed)
    else workspace HEAD is not base_commit
        T-->>M: failed / commit_mismatch, no defects
        M->>M: stop the run (Tester could not work)
    else checks can run
        T->>WS: read diff, HEAD, changed lines
        T->>LLM: criteria as delimited data + API shape
        LLM-->>T: generated test source
        T->>WS: write safe tests under tests/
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
            M->>WS: apply generated_tests (scope and secret checks), commit
            M->>Human: merge gate (approve or reject)
        end
    end

    Note over M,T: Timeout, crash or invalid result: Team 4 writes failed /<br/>AGENT_TIMEOUT, AGENT_ERROR or AGENT_PROTOCOL_ERROR itself.
    Note over M,WS: Team 4 deletes the review workspace after the call.
```

## What each path returns

| Path | `status` | First error code | Next step (agreed routing) |
| --- | --- | --- | --- |
| Approval missing | `blocked_by_guardrail` | `approval_missing` | Asked Team 4 on 2026-12-05 to send it to a human; not yet agreed |
| Commit mismatch | `failed` | `commit_mismatch` | Run stops |
| Defects found | `failed` | `defects_found` | Builder retries with our defects as `repair_context` |
| Inconclusive | `needs_clarification` | `inconclusive` / `untestable_criterion` | Human |
| Pass | `succeeded` | none | Team 4 commits our tests, then the merge gate |
