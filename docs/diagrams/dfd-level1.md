# DFD Level 1: inside the Tester Agent

**Status: draft (S6.1, Sprint 1).** Breaks process 0 of [Level 0](dfd-level0.md) into seven processes. The external entities and stores, and every flow that crosses the edge, are the same as Level 0 (the balance check is at the end).

`pipeline.py` runs the processes in order and stops early when one of them decides the result (for example, a guardrail block). Each process also writes one line to the step log; those arrows are summarised in the table below instead of being drawn seven times.

```mermaid
flowchart TB
    ORCH["Team 4 Orchestrator"]
    CFG[("Trusted config")]
    WS[("Review workspace")]
    LLM["Model provider"]
    ART[("Artifacts store")]
    LOG[("Step log")]

    P1(("1<br/>Validate<br/>envelope"))
    P2(("2<br/>Preflight<br/>guardrails"))
    P3(("3<br/>Generate<br/>tests"))
    P4(("4<br/>Run tests and<br/>measure coverage"))
    P5(("5<br/>Security<br/>scans"))
    P6(("6<br/>Mutation testing<br/>(best effort)"))
    P7(("7<br/>Verdict and<br/>report"))

    ORCH -->|"task envelope"| P1
    P1 -->|"rejection (code, message)"| P7
    P1 -->|"validated task"| P2

    CFG -->|"approval, base_commit,<br/>approved dependencies"| P2
    WS -->|"HEAD commit, diff vs base"| P2
    P2 -->|"block reason"| P7
    P2 -->|"write scope, changed lines,<br/>acceptance criteria"| P3

    P3 -->|"prompt: criteria as delimited data + API shape"| LLM
    LLM -->|"generated test source, token counts"| P3
    P3 -->|"safe generated test files"| WS
    P3 -->|"test-to-criterion map, untestable criteria,<br/>tokens, iterations"| P7

    CFG -->|"check commands, flaky_reruns,<br/>coverage threshold"| P4
    WS -->|"source and test files"| P4
    P4 -->|"per-test outcomes, flaky tests,<br/>changed-line coverage"| P7
    P4 -->|"baseline green?"| P6

    WS -->|"changed files, commits base..head"| P5
    P5 -->|"masked findings (Bandit, secrets, cards)"| P7

    CFG -->|"mutation_testing on/off"| P6
    WS -->|"changed source lines"| P6
    P6 -->|"mutants killed / survived / not run"| P7

    CFG -->|"artifacts_dir"| P7
    P7 -->|"report files + generated_tests patch"| ART
    P7 -->|"result envelope"| ORCH

    P1 & P2 & P3 & P4 & P5 & P6 & P7 -.->|"step line"| LOG
```

## Processes and the modules that will hold them

| # | Process | Module(s) | Story | What it decides |
| --- | --- | --- | --- | --- |
| 1 | Validate envelope | `contract/validation.py`, `contract/models.py` | S0.1 | Envelope accepted, or rejected with a code (`invalid_envelope`, `unsupported_version`, …) |
| 2 | Preflight guardrails | `guardrails/preflight.py`, `guardrails/scope.py` | S0.6, S2.1, S0.7 | `blocked_by_guardrail` (approval missing, protected branch, no write scope, suspected injection, unapproved dependency) or `failed` / `commit_mismatch` |
| 3 | Generate tests | `generation/criteria.py`, `generation/generator.py`, `llm/clients.py` | S1.1, S1.2 | Tests per criterion; `untestable_criterion`; `test_generation_failed` after `max_iterations` |
| 4 | Run tests and measure coverage | `execution/runner.py`, `execution/diffparse.py`, `tools/sandbox.py`, `tools/git.py` | S2.2 | Pass/fail per test, flaky tests, changed-line coverage |
| 5 | Security scans | `security/static_analysis.py`, `security/secret_scan.py` | S4.1, S4.2, S4.3 | Bandit Medium/High on added lines, secrets, card numbers (blocking) |
| 6 | Mutation testing | `quality/mutation.py` | S3.1 | Survived mutants (low-severity notes); skipped first when the budget runs short (ADR-0007) |
| 7 | Verdict and report | `reporting/report.py` | S2.3 | Verdict pass / fail / inconclusive, folded into `status` (ADR-0005) |
| — | Runs 1–7 in order, budget guard | `pipeline.py` (called by `adapter.py` for Team 4, `cli.py` standalone) | S0.5, S0.6, S0.8 | — |

## Balance check against Level 0

| Level 0 flow | Level 1 process(es) at the edge |
| --- | --- |
| Task envelope in | 1 |
| Trusted config in | 2, 4, 6, 7 |
| Source, diff, HEAD in | 2, 4, 5, 6 |
| Generated test source in / prompt out | 3 |
| Generated test files out to workspace | 3 |
| Report files and `generated_tests` patch out | 7 |
| Step log lines out | 1–7 |
| Result envelope out | 7 |

No flow appears here that is not on Level 0, and none of Level 0's flows is missing.
