# Sequence: Tester call and intended verification

**Status: S6.2 working draft.** Diagram 1 describes local `main` at `40cd9d1`, aligned with the [Level 0 DFD](dfd-level0.md), [Level 1 DFD](dfd-level1.md) and [architecture views](architecture.md). Parts A–C describe the intended full workflow.

The [frozen contract](../../contracts/TESTER_CONTRACT.md) and [ADR-0005](../adr/0005-status-vs-verdict.md) document Team 4's agreement to route on `status` and the first error code. The contract and [ADR-0007](../adr/0007-artifacts-generated-tests-and-budget.md) report implementation of routing, artifact configuration and patch handling in Govern-Repo commit `0f4ac3c`. Govern-Repo's implementation was not independently reverified in this review; the earlier statement that the agreed routing was not implemented is outdated relative to those records. Team 4 owns the integrated NP-101 orchestration, workspace lifecycle, commits and human gates.

## Diagram 1: current Tester implementation at `40cd9d1`

```mermaid
sequenceDiagram
    autonumber
    participant M as Team 4 manager
    participant A as Tester adapter
    participant C as Local trusted configuration
    participant P as Tester pipeline
    participant W as Review workspace
    participant L as StepLogger / JSONL
    participant R as ReplayLLM / local recordings

    M->>A: run(task, repo_path, config)
    A->>A: parse and validate task
    alt Invalid task with usable run_id and task_id
        A-->>M: validated failed result with validation error code
    else Invalid task without usable identifiers
        A-->>M: raise envelope exception
    else Valid task
        opt artifacts_dir supplied in trusted config
            A->>A: check absolute path outside repo_path
        end
        alt Supplied artifacts_dir invalid
            A-->>M: validated failed / artifacts_dir_invalid
        else Valid or absent artifacts_dir
            A->>C: load YAML and environment overrides
            C-->>A: local Tester settings
            A->>A: apply workspace path, base commit and optional artifact root
            A->>P: run parsed task with settings, approval and approved dependencies
            P->>P: parse and validate task again
            P->>L: validation / passed
            P->>P: check PLAN_APPROVAL, matching run_id and approved is true
            alt Approval missing or invalid
                P->>L: approval / blocked
                Note over P: Select blocked_by_guardrail / approval_missing
            else Approval valid
                P->>L: approval / passed
                P->>P: check target branch, configured base commit,<br/>and effective test-write scope in that order
                Note over P,W: Read workspace HEAD only if branch check passes<br/>and a trusted base_commit is configured
                alt Target branch protected
                    P->>L: branch / blocked
                    Note over P: Select blocked_by_guardrail / protected_branch
                else Configured commit mismatch or HEAD unreadable
                    P->>L: commit / failed
                    Note over P: Select failed / commit_mismatch
                else No effective test-write scope
                    P->>L: write_scope / blocked
                    Note over P: Select blocked_by_guardrail / no_test_write_scope
                else Preflight passed
                    P->>L: preflight / passed
                    P->>P: parse criteria and check testability
                    alt Criterion needs clarification
                        P->>L: testability / needs_clarification
                        Note over P: Select needs_clarification / untestable_criterion with questions
                    else Criteria testable
                        P->>P: select configured provider
                        alt Gemini or Ollama
                            P->>L: provider / failed
                            Note over P: Select failed / provider_unavailable
                        else mock or replay
                            P->>R: open ticket-and-task recording or ticket-level fallback
                            alt No recording
                                R-->>P: NoRecording
                                P->>L: generation / not_run
                                Note over P: Select needs_clarification / inconclusive
                            else Recording available
                                R-->>P: replay client ready
                                P->>W: read top-level Python source and inspect local modules
                                W-->>P: source and module inputs
                                loop Until candidates pass or attempts are exhausted
                                    P->>R: versioned prompt with criteria, API shapes and any feedback
                                    R-->>P: same recorded reply each attempt
                                    P->>P: validate candidate paths, source, imports and criterion traceability
                                end
                                alt Candidate validation fails
                                    P->>L: generation / failed
                                    Note over P: Select failed / test_generation_failed with errors and attempts
                                else Candidates accepted in memory
                                    P->>L: generation / passed
                                    P->>L: checks / not_run
                                    Note over P: Select needs_clarification / inconclusive<br/>with candidate summary and attempts
                                end
                            end
                        end
                    end
                end
            end
            P->>P: construct and validate the selected envelope
            P-->>A: zero tests run, no defects or artifacts
            A-->>M: result envelope as a dict
        end
    end
    Note over M,A: The frozen contract assigns timeouts, exceptions<br/>and invalid results to Team 4
```

Addressable task and artifact-directory rejections occur before pipeline logging. The pipeline appends events to `<artifacts root>/<run_id>/<task_id>/steps.jsonl`. The root comes from Team 4 or local settings. Configuration and logging errors can propagate. Trusted approved dependencies feed import validation. The trusted `check_commands` setting awaits execution integration.

Replay stays local for both `mock` and `replay`. The iteration limit permits one initial attempt plus `max_iterations` repairs, with zero repairs when omitted. Candidate counts go into the summary and attempts into metrics. The secret scanner, Bandit scanner and verdict rules remain standalone. The pipeline leaves candidates in memory and performs no external model call, test execution, runtime scan or check-derived verdict.

## Intended full verification workflow: parts A?C

**Illustrative integration sketch.** Part A includes responsibilities already present in the Tester. Parts B and C also show planned protections, checks and artifact handling. The order of remaining integrations still needs agreement. Continuation labels describe logical handoffs within the same run.

### Part A: Approval, preparation and preflight

```mermaid
sequenceDiagram
    autonumber
    actor H as Human reviewer
    participant M as Team 4 manager
    participant B as Builder agent
    participant W as Review workspace
    participant T as Tester
    participant L as JSONL step log

    H->>M: plan approval decision
    alt Plan approval denied or absent
        M->>H: stop and request human review with no Builder execution
        Note over M,H: No workspace exists and parts B and C do not run
    else Plan approval granted
        M->>M: record plan approval in trusted configuration
        M->>B: implementation task
        B-->>M: Builder result and patch
        M->>W: prepare workspace and apply uncommitted patch
        M->>T: run(task, repo_path, config)
        T->>T: validate task and trusted plan approval
        T->>L: implemented validation and approval events
        alt Missing plan approval
            T-->>M: blocked_by_guardrail / approval_missing
            Note over M,T: Skip part B and continue to part C for routing and cleanup
        else Approved for further checks
            T->>W: repository data and authorized write-scope checks
            T->>L: implemented branch, commit or write-scope failure event<br/>or preflight passed
            alt Repository or write-scope guardrail stops work
                T-->>M: contract-compliant blocked or failed result
                Note over M,T: Skip part B and continue to part C for routing and cleanup
            else Checks can proceed
                T->>T: assess acceptance-criteria testability
                T->>L: implemented testability clarification event when needed
                Note over T,L: Logging successful testability is planned
                alt Criterion untestable
                    T-->>M: needs_clarification / untestable_criterion with questions
                    Note over M,T: Skip part B and continue to part C for routing and cleanup
                else Criteria testable
                    Note over T,W: Continue to part B with authorized scope and testable criteria
                end
            end
        end
    end
```

### Part B: Pre-model protection and checks

**Entry:** Part A reached its testable-criteria continuation with approval and guardrails satisfied. An unsafe or inconclusive pre-model decision stops the model call; its contract result mapping remains pending agreement.

```mermaid
sequenceDiagram
    autonumber
    participant M as Team 4 manager
    participant W as Review workspace
    participant T as Tester
    participant S as Proposed security protection
    participant LLM as External model provider
    participant X as Sandboxed tools
    participant L as Planned JSONL step log

    T->>S: proposed pre-model security request
    S-->>T: proposed security decision
    Note over T,S: Interface and enforcement pending agreement<br/>Sensitive source must be protected before any model call
    T->>L: planned pre-model security outcome event
    alt Security decision unsafe or inconclusive
        T-->>M: stop before model call with result mapping pending agreement
        Note over M,T: Skip remaining checks and continue to part C for routing and cleanup
    else Security decision permits model interaction
        T->>LLM: appropriately protected prompt
        LLM-->>T: generated test source
        T->>T: validate generated code and allowed imports
        T->>L: planned generation and code-safety events
        T->>W: write authorized tests within tests/ and allowed_paths
        T->>X: execute tests and changed-line coverage
        T->>X: run required runtime security checks
        opt Budget and baseline permit best-effort mutation
            T->>X: run mutation testing
        end
        Note over T,X: Budget enforcement and missing required checks<br/>must not yield a successful verdict
        X-->>T: test, coverage and security results<br/>plus mutation results if run
        T->>L: planned execution, security, mutation and budget events
        Note over T,M: Continue to part C with check outcomes or a Tester failure
    end
```

### Part C: Results, routing and cleanup

**Entry:** Part A or B has produced a terminal block, clarification, failure or pending security outcome, or Part B has produced check outcomes for aggregation. A denied plan before workspace creation ends in Part A. Early terminal paths skip verdict aggregation and artifacts unless applicable. The pending security outcome must be mapped by an agreed contract-compliant decision before routing.

```mermaid
sequenceDiagram
    autonumber
    actor H as Human reviewer
    participant M as Team 4 manager
    participant B as Builder agent
    participant R as Prepared repository
    participant W as Review workspace
    participant T as Tester
    participant A as Artifacts directory
    participant L as Planned JSONL step log

    alt Part B produced check outcomes
        T->>T: aggregate verdict and contract-compliant result
        T->>L: planned verdict and reporting events
        T->>A: reports and generated_tests patch when applicable
        T-->>M: result envelope
    else Part A or B stopped early
        Note over T,M: Use the returned block, clarification or failure<br/>Pre-model security result mapping remains pending agreement
    end
    alt failed / defects_found
        M->>B: retry with defects as repair_context<br/>up to 3 total Builder attempts
    else needs_clarification or blocked_by_guardrail
        M->>H: request human review or clarification
    else failed with non-defects error
        M->>M: stop the run
    else succeeded after all required checks
        M->>R: commit Builder changes and checked generated-tests patch
        M->>H: request separate merge approval
        H-->>M: approve or reject merge
    else pre-model security result mapping unresolved
        M->>M: stop and await agreed handling
    end
    M->>W: clean up review workspace after Tester call
```

The prior sequence documented up to three total Builder attempts. The pinned Team 4 contract permits `repair_context.attempt` 2 or 3; the frozen Tester contract and ADRs do not independently specify the retry count. Team 4 must confirm its current behavior. This limit is distinct from the Tester's `constraints.max_iterations`. Planned JSONL events shown above represent future observability, not a claim every event is implemented.

The generated tests must be written only within the intersection of `tests/` and `constraints.allowed_paths`; execution reads those files from the workspace. Team 4 applies scope and secret checks to the `generated_tests` patch and owns commits and the merge gate (ADR-0007). Artifacts are written outside the disposable workspace when a trusted artifact directory is available; the contract defines the no-artifact fallback. A required check that does not run must never count as passed. Budget exhaustion has its contract-specific failure code rather than a fabricated pass.

## Participants, paths and notation

- **Team 4 manager** owns orchestration and passes `task`, `repo_path` and trusted `config`; **human reviewer** supplies the plan decision and later merge decision. The **Builder** creates the proposed change. The **prepared repository** and disposable **review workspace** are distinct.
- The **adapter** validates the Team 4 call and a supplied artifact directory. The **pipeline** checks approval, preflight and testability before generation through local **ReplayLLM** recordings. **StepLogger / JSONL** appends step events. The intended workflow adds pre-model protection, external model exchange, sandboxed tools and persistent report and patch outputs.
- Solid messages are calls or data sent; dashed messages are returns. `alt`/`else` denote mutually exclusive paths, `opt` denotes conditional work, and notes give context. In the intended-workflow parts these conventions show an illustrative design and do not establish implementation status or settle unresolved ordering.
- The current sequence returns guardrail stops, clarification or Tester failures as applicable. A missing recording or accepted candidates without verification yields `needs_clarification / inconclusive`. Team 4 handles exceptions, timeouts and invalid results under the contract.
- For the intended result paths, Team 4 routes `failed / defects_found` to Builder repair; other Tester failures stop the run; `needs_clarification` and `blocked_by_guardrail` require a human; only `succeeded` goes toward the merge gate. These are documented agreements, not a fresh verification of Govern-Repo.

## Pending integration dependencies

1. Agree on pre-model security inputs, enforcement and contract result mapping before enabling an external provider.
2. Integrate the standalone Gitleaks scanner and verify history availability, tool availability and patch coverage in Team 4's workspace. The scanner can snapshot uncommitted changes in an isolated clone.
3. Agree how unchanged-line High Bandit findings enter verdict and contract reporting while preserving severity. The standalone verdict rules block supplied Medium or higher defects, and the frozen contract bars High defects in a `succeeded` result.
4. Agree the order of remaining integrations for working-tree diff and scope, pre-model protection, generation and execution. Preserve approval, preflight and testability before provider selection.
5. Integrate and verify execution, standalone scanners, evidence aggregation, verdict rules and artifact output. Confirm Team 4's current orchestration and artifact handling for the integrated NP-101 sequence.
