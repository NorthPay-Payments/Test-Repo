# Sequence: Tester call and intended verification

**Status: S6.2 working draft.** Diagram 1 describes the Tester implementation at local `main` snapshot `4424251`; The three intended-workflow parts describe intended functionality and cross-team context, not an implemented or fully agreed execution order. S1.1, S4.1 and S4.2 are separate unmerged PR work.

The [frozen contract](../../contracts/TESTER_CONTRACT.md) and [ADR-0005](../adr/0005-status-vs-verdict.md) document Team 4's agreement to route on `status` and the first error code. The contract and [ADR-0007](../adr/0007-artifacts-generated-tests-and-budget.md) report implementation of routing, artifact configuration and patch handling in Govern-Repo commit `0f4ac3c`. Govern-Repo's implementation was not independently reverified in this review; the earlier statement that the agreed routing was not implemented is outdated relative to those records. Team 4 owns the integrated NP-101 orchestration, workspace lifecycle, commits and human gates.

## Diagram 1: current Tester implementation at `4424251`

```mermaid
sequenceDiagram
    autonumber
    participant M as Team 4 manager
    participant A as Tester adapter
    participant C as Local trusted configuration
    participant P as Tester pipeline
    participant L as StepLogger / JSONL
    participant Mock as Internal MockLLM

    M->>A: run(task, repo_path, config)
    A->>A: parse and validate task
    alt Invalid task with usable run_id and task_id
        A->>A: construct and validate failed result
        A-->>M: failed / validation error code
    else Invalid task without usable identifiers
        A-->>M: raise envelope exception
        Note over M,A: Contract: Team 4 handles agent exception
    else Valid task
        opt artifacts_dir supplied in trusted config
            A->>A: validate absolute path outside repo_path
        end
        alt Supplied artifacts_dir invalid
            A->>A: construct and validate failed result
            A-->>M: failed / artifacts_dir_invalid
        else Valid or absent artifacts_dir
            A->>C: load YAML settings and environment overrides
            C-->>A: local Tester configuration
            A->>A: apply repo_path, base_commit, artifacts_dir and approval
            Note over A,C: If artifacts_dir is absent, use configured log root<br/>and return no artifacts in this skeleton
            A->>P: run validated task with trusted configuration and approval
            P->>P: parse and validate task again
            P->>L: validation / passed
            P->>P: check PLAN_APPROVAL, matching run_id and approved is true
            alt Approval missing or invalid
                P->>L: approval / blocked
                P->>P: construct and validate blocked result
                P-->>A: blocked_by_guardrail / approval_missing
                A-->>M: blocked result envelope
            else Approval valid
                P->>L: approval / passed
                P->>P: validate configured provider
                alt Provider is not mock
                    P-->>A: raise NotImplementedError
                    A-->>M: propagate exception
                else Provider is mock
                    P->>Mock: generate fixed walking-skeleton probe
                    Mock-->>P: default empty response
                    Note over P,Mock: Response is ignored and no tests are generated
                    P->>L: checks / not_run
                    P->>P: construct and validate inconclusive result
                    P-->>A: needs_clarification / inconclusive<br/>tests_run=0, iterations=0, tokens=0
                    A-->>M: inconclusive result envelope
                end
            end
        end
    end
    Note over M,A: Contract: Team 4 handles timeout, exception or invalid result<br/>as its own failed result. Config and logging errors can also propagate.
```

The adapter validates the task before checking a supplied `artifacts_dir`; both may return before the pipeline and its log exist. Local config includes model and check settings, while Team 4 supplies trusted approval, `base_commit`, `artifacts_dir`, check commands and approved dependencies. The current adapter uses approval, path, base commit and an optional artifact root; check commands and approved dependencies are for later stories. An absent approval is passed as no approval and blocks. No provider validation or invocation happens on the blocked path. The current pipeline does not run repository, generation, scanning or execution checks.

## Intended full verification workflow: parts A?C

**Illustrative integration sketch, not an approved complete order.** The three parts show necessary relationships and outcomes; the relative ordering of planned checks remains subject to integration agreement. No planned stage is claimed as implemented at `4424251`. Continuation labels describe logical handoffs within the same run, not new contract fields or messages.

### Part A: Approval, preparation and preflight

```mermaid
sequenceDiagram
    autonumber
    actor H as Human reviewer
    participant M as Team 4 manager
    participant B as Builder agent
    participant W as Review workspace
    participant T as Tester
    participant L as Planned JSONL step log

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
        T->>L: planned validation and approval events
        alt Missing plan approval
            T-->>M: blocked_by_guardrail / approval_missing
            Note over M,T: Skip part B and continue to part C for routing and cleanup
        else Approved for further checks
            T->>W: repository data and authorized write-scope checks
            T->>L: planned guardrail outcome event
            alt Repository or write-scope guardrail stops work
                T-->>M: contract-compliant blocked or failed result
                Note over M,T: Skip part B and continue to part C for routing and cleanup
            else Checks can proceed
                T->>T: assess acceptance-criteria testability
                T->>L: planned testability outcome event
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
- The **adapter** validates and converts the Team 4 call; the **pipeline** checks approval and currently probes the internal **MockLLM**; **StepLogger / JSONL** appends step records under the configured artifacts root. The intended workflow adds an external **model provider**, proposed pre-model **security protection**, **sandboxed tools** and persistent **artifacts directory**.
- Solid messages are calls or data sent; dashed messages are returns. `alt`/`else` denote mutually exclusive paths, `opt` denotes conditional work, and notes give context. In the intended-workflow parts these conventions show an illustrative design and do not establish implementation status or settle unresolved ordering.
- The approved skeleton currently returns `needs_clarification / inconclusive`; addressable invalid tasks and invalid artifact directories can produce `failed`; a missing approval gives `blocked_by_guardrail`. An unaddressable invalid task and unsupported provider raise. Team 4's contract describes handling exceptions, timeouts and invalid results.
- For the intended result paths, Team 4 routes `failed / defects_found` to Builder repair; other Tester failures stop the run; `needs_clarification` and `blocked_by_guardrail` require a human; only `succeeded` goes toward the merge gate. These are documented agreements, not a fresh verification of Govern-Repo.

## Pending integration dependencies

1. Agree the pre-model security interface, its inputs and enforcement; prevent sensitive source from reaching a model before that protection is effective.
2. Resolve Gitleaks history availability and scanning of the uncommitted Builder patch: commit-history scanning cannot by itself see a patch that is not in history.
3. Resolve the unchanged-line High Bandit finding versus the frozen result contract through the agreed decision process; do not change severity or contract silently.
4. Reconcile the final order of approval, testability, repository/scope validation, security checks, generation and execution with the integrating stories. Preserve approval before testability and model invocation; the rest of the inter-stage order requires agreement.
5. Integrate and verify S1.1, S4.1, S4.2 and the remaining execution/verdict stories before describing them as operational. Team 4 must confirm its current orchestration and artifact behavior for the integrated NP-101 sequence.
