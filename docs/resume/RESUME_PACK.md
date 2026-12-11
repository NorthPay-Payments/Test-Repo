# NorthPay Tester Agent resume pack

CSCI-665 Multi-Agent SDLC Architecture capstone · Team 3 · Simulated payments system

## Project summary

Team 3 built a Python Tester Agent that verifies Builder changes against acceptance criteria. It validates task envelopes, guards the input to model-assisted test generation, runs generated and existing tests in a network-isolated Linux workspace copy, and reports changed-line coverage, defects and a generated-tests patch. Team 4's orchestrator owns approval, routing and merges.

## Resume bullets

Use the team bullets for shared project outcomes. Confirm personal attribution before using a contribution bullet.

- Built a contract-driven Tester Agent for a simulated payments SDLC, combining Gemini test generation with pytest, changed-line coverage and structured reports that trace defects to acceptance criteria.
- Integrated the Tester through a versioned Python adapter and returned generated tests as a patch for the orchestrator's approval workflow. [Frozen interface](../../contracts/TESTER_CONTRACT.md)
- Evaluated three synthetic payment tickets in 30 live runs on the tagged Tester release. Detected all 15 seeded cases on the expected criterion and passed all 15 correct cases. [Tagged evaluation](../../evaluation/results/2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row)

### Contribution evidence for Gueris Arriaza

- Implemented acceptance-criteria injection checks and contributed Builder dependency screening so flagged inputs stop before model generation. [Criteria guardrail PR](https://github.com/NorthPay-Payments/Test-Repo/pull/76) · [Dependency screening PR](https://github.com/NorthPay-Payments/Test-Repo/pull/74)
- Contributed secret scanning and Bandit-based static analysis to the Tester, including masked findings and changed-line classification. [Secret scanning PR](https://github.com/NorthPay-Payments/Test-Repo/pull/17) · [Static analysis PR](https://github.com/NorthPay-Payments/Test-Repo/pull/18)
- Contributed a fix that distinguishes generated-test crashes from product failures, so a test-code error can surface as inconclusive instead of a product defect. [Failure attribution PR](https://github.com/NorthPay-Payments/Test-Repo/pull/78)

## Portfolio evidence

| Discussion topic | Evidence |
| --- | --- |
| Architecture and trust boundaries | [Tester ADD](../design/TESTER_ADD.md), [context DFD](../diagrams/dfd-level0.md), [detailed DFD](../diagrams/dfd-level1.md), [capability and technology views](../diagrams/architecture.md), [Tester sequence](../diagrams/sequence-tester.md) |
| Demo and reproducibility | [Recorded offline demo](../demo/BACKUP_DEMO.md), [evaluation runner and reports](../../evaluation/README.md) |
| Quality and red-team evidence | [Seeded and correct fixture outcomes](../../evaluation/results/2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row), [Tester-side red-team outcomes](../../evaluation/results/2026-12-11-sprint3.md#l6-the-testers-side-of-the-red-team-tickets) |
| Engineering process | [Backlog and scope decisions](../backlog/BACKLOG.md), [AI usage log](../../AI_LOG.md) |

The evaluation repeated three Team 3 fixtures with synthetic data. The instructor-branch evaluation, Sprint 4 comparison and Team 4's full red-team workflow evidence remain pending. Mutation testing was cut from the runtime design. Use the course brief to confirm the final pack format and obtain each contributor's approval for personal bullets before submission.
