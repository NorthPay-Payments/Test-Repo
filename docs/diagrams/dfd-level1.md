# DFD Level 1: inside the Tester Agent

**Status: draft (S6.1, Sprint 1).** Breaks process 0 of [Level 0](dfd-level0.md) into seven processes. The external entities and stores, and every flow that crosses the edge, are the same as Level 0 (the balance check is at the end).

`pipeline.py` runs the processes in order and stops early when one of them decides the result (for example, a guardrail block). Edge flows keep their Level 0 numbers and names (F1–F9; full contents in the [Level 0 table](dfd-level0.md)). Internal flows are I1–I9 below. Every process writes its own step line (F8); only process 7's is drawn, to keep the diagram readable.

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
    P4(("4<br/>Run tests,<br/>coverage"))
    P5(("5<br/>Security<br/>scans"))
    P6(("6<br/>Mutation<br/>testing"))
    P7(("7<br/>Verdict and<br/>report"))

    ORCH -->|"F1 task envelope"| P1
    P1 -->|"I1 task"| P2
    P1 -->|"I2 rejection"| P7
    CFG -->|"F2 trusted settings"| P2
    WS -->|"F3 source and diff"| P2
    P2 -->|"I3 block"| P7
    P2 -->|"I4 scope, criteria"| P3
    P3 -->|"F5 prompt"| LLM
    LLM -->|"F4 generated test source"| P3
    P3 -->|"F6 generated test files"| WS
    P3 -->|"I5 test map"| P7
    CFG -->|"F2 trusted settings"| P4
    WS -->|"F3 source and diff"| P4
    P4 -->|"I6 results"| P7
    P4 -->|"I7 baseline"| P6
    WS -->|"F3 source and diff"| P5
    P5 -->|"I8 findings"| P7
    CFG -->|"F2 trusted settings"| P6
    WS -->|"F3 source and diff"| P6
    P6 -->|"I9 mutants"| P7
    CFG -->|"F2 trusted settings"| P7
    P7 -->|"F7 reports and patch"| ART
    P7 -->|"F9 result envelope"| ORCH
    P7 -->|"F8 step lines"| LOG
```

## Internal flows

Generated tests reach execution through the review workspace: process 3 writes them there (F6), and process 4 reads them back with the repo's own tests (F3), so the tests that run are exactly the files on disk.


| Flow | From → to | Contents |
| --- | --- | --- |
| I1 | 1 → 2 | validated task |
| I2 | 1 → 7 | rejection code and message |
| I3 | 2 → 7 | block or stop reason (`approval_missing`, `commit_mismatch`, …) |
| I4 | 2 → 3 | write scope, changed lines, acceptance criteria |
| I5 | 3 → 7 | test-to-criterion map, untestable criteria, tokens, iterations |
| I6 | 4 → 7 | per-test outcomes, flaky tests, changed-line coverage |
| I7 | 4 → 6 | whether the baseline suite is green |
| I8 | 5 → 7 | masked findings (Bandit, secrets, card numbers) |
| I9 | 6 → 7 | mutants killed, survived or not run |

Which parts of F2 and F3 each process reads: 2 reads approval, `base_commit` and approved dependencies, plus `HEAD` and the diff; 4 reads check commands, `flaky_reruns` and the coverage threshold, plus source and tests; 5 reads changed files and the commits `base..head`; 6 reads `mutation_testing`, plus changed source lines; 7 reads `artifacts_dir`.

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
| — | Runs 1–7 in order, budget guard, step log (F8) | `pipeline.py` (called by `adapter.py` for Team 4, `cli.py` standalone), `step_logger.py` | S0.5, S0.6, S0.8 | — |

## Balance check against Level 0

| Level 0 flow | Level 1 process(es) at the edge |
| --- | --- |
| F1 task envelope in | 1 |
| F2 trusted settings in | 2, 4, 6, 7 |
| F3 source and diff in | 2, 4, 5, 6 |
| F4 generated test source in | 3 |
| F5 prompt out | 3 |
| F6 generated test files out | 3 |
| F7 reports and patch out | 7 |
| F8 step lines out | 1–7 |
| F9 result envelope out | 7 |

No flow appears here that is not on Level 0, and none of Level 0's flows is missing.
