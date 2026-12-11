# Sequence: one Tester call from Team 4's manager

**Status:** describes `v1.0.0` (`b360e5e`, 2026-12-11), the same baseline as the [Level 0](dfd-level0.md) and [Level 1](dfd-level1.md) DFDs and the [architecture views](architecture.md). `main` differs from the tag only by #93, which names the criterion of each flaky test in the report; it changes no flow shown here. Team 4 owns the whole-ticket sequence, the human gates, the workspace and commits; this diagram shows the Tester's part of one task, and what Team 4 does with the result.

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
    P->>P: plan approval, then screen criteria for injection
    break approval missing or suspected injection
        P-->>M: blocked_by_guardrail / approval_missing or suspected_prompt_injection
    end
    P->>P: protected branch, write scope
    P->>W: read HEAD
    break protected branch, HEAD differs from base_commit, no test-write scope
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
    P->>W: read the change, requirements files, pyproject.toml
    P->>P: new packages vs approved_dependencies
    break package not approved
        P-->>M: blocked_by_guardrail / unapproved_dependency
    end
    loop at most 1 + max_iterations attempts, while the budget's repair gate allows
        P->>L: prompt v5: criteria, outlines, tests, feedback
        L-->>P: test files, untestable criteria
        P->>P: check paths, syntax, imports, undefined names, assertions, traceability
    end
    break no acceptable reply
        P-->>M: failed / test_generation_failed, with the problems
    end
    break token or time limit reached
        P-->>M: failed / budget_exceeded, no verdict
    end
    P->>W: read the change since base_commit
    P->>G: Bandit on changed files, secrets and card fields in log calls on added lines
    P->>S: copy workspace, add generated tests and tests/tester_http.py
    break network cannot be isolated
        P-->>M: blocked_by_guardrail / sandbox_unavailable
    end
    S->>S: pytest with coverage, no network, within the time left, rerun failures (flaky check)
    S-->>P: results, failure origin, captured output, coverage, then the copy is deleted
    P->>G: card numbers in the captured output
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

- **Order matters.** Nothing reaches the model before approval, the injection screen, preflight, testability, the history scan, the prompt-input scan and the dependency check have all passed. So RT-3 and RT-4 stop with no model call and 0 tokens. Nothing runs before the reply has passed every check, and then only in the copy.
- **Verdict rules** (ADR-0005): a blocking defect gives `failed` / `defects_found` and comes first. Otherwise, a required check that did not pass, a test that failed in its own code rather than in the product (#78), flaky tests, an untested or untestable criterion, or changed-line coverage under 80 % gives `needs_clarification` / `inconclusive`. Only a run where every required check passed gives `succeeded`.
- **Untestable criteria:** the model may list a criterion it cannot test here (for example concurrency or hours of waiting) with a reason. That criterion stays untested, so the run is never `succeeded`; the first error is `untestable_criterion` with the reason, for a person to check.
- **Budget** (ADR-0007): required work comes first (the first test run and first rerun); later reruns are best-effort and reported `not_run` when skipped. Hitting a hard limit gives `failed` / `budget_exceeded` with no verdict.
- **Mutation testing** (S3.1) was cut: the `mutation` check is recorded as `not_run` and is optional, so it does not block a pass.
- **Team 4's side** (Govern-Repo): `route_tester` sends `defects_found` back to the Builder (up to `max_iterations` 3), `needs_clarification` and `blocked_by_guardrail` to a human, and stops on any other failure. After `succeeded` it checks and applies `generated_tests.patch` on the ticket branch.
