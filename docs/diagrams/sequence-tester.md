# Sequence: one Tester call from Team 4's manager

**Status:** describes the Tester implementation at `db42543`, the same baseline as the [Level 0](dfd-level0.md) and [Level 1](dfd-level1.md) DFDs and the [architecture views](architecture.md). Team 4 owns the whole-ticket sequence, the human gates, the workspace and commits; this diagram shows the Tester's part of one task, and what Team 4 does with the result.

```mermaid
sequenceDiagram
    autonumber
    participant M as Team 4 manager
    participant A as Tester adapter
    participant P as Tester pipeline
    participant W as Review workspace
    participant G as Gitleaks and scanners
    participant L as Model (Gemini or recording)
    participant S as Sandbox copy
    participant R as Artifacts and step log

    M->>A: run(task, repo_path, config)
    A->>A: validate task and artifacts_dir
    break invalid
        A-->>M: failed / invalid_envelope or artifacts_dir_invalid
    end
    A->>P: task, settings, approval, base_commit
    P->>P: verify recorded plan approval
    break missing approval
        P-->>M: blocked_by_guardrail / approval_missing
    end
    P->>P: screen acceptance criteria for injection
    break suspected injection
        P-->>M: blocked_by_guardrail / suspected_prompt_injection
    end
    P->>W: check branch request, HEAD and test-write scope
    break protected branch, HEAD mismatch or no test-write scope
        P-->>M: blocked_by_guardrail or failed, with the code
    end
    P->>P: criteria testable (EARS)?
    break not testable as written
        P-->>M: needs_clarification / untestable_criterion, with questions
    end
    P->>G: Gitleaks over history since base_commit
    P->>W: read source and helper outlines, existing tests
    P->>G: scan the exact prompt inputs
    break secret found
        P-->>M: blocked_by_guardrail / secret_history_detected or prompt_source_secret_detected
    end
    P->>W: check changed imports and declarations against the dependency allow-list
    break unapproved dependency
        P-->>M: blocked_by_guardrail / unapproved_dependency
    end
    loop at most 1 + max_iterations attempts within the budget
        P->>L: prompt v5: criteria, outlines, tests, feedback
        L-->>P: test files, untestable criteria
        P->>P: check paths, syntax, imports, assertions, traceability
    end
    break no acceptable reply
        P-->>M: failed / test_generation_failed, with the problems
    end
    P->>W: read the change since base_commit
    P->>G: Bandit, added-line secrets and static card-logging scan
    P->>S: copy workspace, add generated tests and tests/tester_http.py
    break required network isolation unavailable
        P-->>M: blocked_by_guardrail / sandbox_unavailable
    end
    S->>S: pytest with coverage and isolated reruns within the remaining budget
    S-->>P: results, coverage and captured output
    P->>G: scan captured output for card numbers
    Note over P: Required work stops on budget exhaustion
    P->>P: defects per criterion, changed-line coverage, verdict
    P->>R: test_report, defects, coverage (and generated_tests.patch after a pass)
    P->>R: step lines
    P-->>A: result
    A-->>M: result envelope
    alt succeeded
        M->>M: commit Builder change and apply generated_tests.patch, then merge gate
    else failed / defects_found
        M->>M: send the defects to the Builder for a repair attempt
    else needs_clarification or blocked_by_guardrail
        M->>M: hand to a human
    else failed with another code
        M->>M: stop the ticket
    end
```

## Notes

- **Order matters.** Nothing reaches the model before approval, criteria injection screening, preflight, testability, the history scan, the prompt-input scan and dependency screening have all passed. Nothing runs before the reply has passed every check, and then only in the copy.
- **Verdict rules** (ADR-0005): a blocking defect gives `failed` / `defects_found` and comes first. Otherwise, a required check that did not pass, flaky tests, an untested or untestable criterion, or changed-line coverage under 80 % gives `needs_clarification` / `inconclusive`. Only a run where every required check passed gives `succeeded`.
- **Untestable criteria:** the model may list a criterion it cannot test with a reason. That criterion stays untested and prevents `succeeded`. On an inconclusive result, `untestable_criterion` is the first error. A blocking defect still takes precedence.
- **Mutation testing** (S3.1) was cut: the `mutation` check is recorded as `not_run` and is optional, so it does not block a pass.
- **Team 4's side** (Govern-Repo): `route_tester` sends `defects_found` back to the Builder (up to `max_iterations` 3), `needs_clarification` and `blocked_by_guardrail` to a human, and stops on any other failure. After `succeeded` it checks and applies `generated_tests.patch` on the ticket branch.
