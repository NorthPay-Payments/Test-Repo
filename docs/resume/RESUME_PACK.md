# NorthPay Tester Agent resume pack

CSCI-665 Multi-Agent SDLC Architecture capstone · Team 3 · Simulated payments system

**Team size:** Three contributors. Nicholas Taormina (Product Owner), Ryan Fagan (Tech Lead), and Gueris Arriaza (Quality Lead). [Project roles](../plan/PROJECT_PLAN.md#2-stakeholders-and-roles)

## Project summary

Team 3 built a Python Tester Agent that verifies Builder changes against acceptance criteria. It validates task envelopes, guards the input to model-assisted test generation, runs generated and existing tests in a network-isolated Linux workspace copy, and reports changed-line coverage, defects and a generated-tests patch. Team 4's orchestrator owns approval, routing and merges.

## Resume bullets

These bullets describe shared project outcomes. Each contributor should confirm and name their own work before adapting a bullet for a personal resume.

- Built a contract-driven Tester Agent for a simulated payments SDLC, combining Gemini test generation with pytest, changed-line coverage and structured reports that trace defects to acceptance criteria. [Tester ADD](../design/TESTER_ADD.md)
- Integrated the Tester through a versioned Python adapter and returned generated tests as a patch for the orchestrator's approval workflow. Team 4's manager calls it live, and in Team 4's runs it received and routed the real Builder's changes; no ticket finished all its tasks before the deadline because the Builder failed later tasks. [Frozen interface](../../contracts/TESTER_CONTRACT.md) · [Team 4 integration notes](../design/TESTER_ADD.md#9-human-approval-and-team-4-integration)
- Evaluated three synthetic payment tickets in 30 live runs on the tagged Tester release. Detected all 15 seeded cases on the expected criterion and passed all 15 correct cases. [Tagged evaluation](../../evaluation/results/2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row)

### Contribution evidence for Ryan Fagan (Tech Lead)

- Designed the Tester's architecture and its interface with Team 4's orchestrator: a Python adapter and a versioned JSON contract, frozen with Team 4 and tagged `v1.0.0` (ADR 0001), with contract tests for all four result statuses. [Adapter PR](https://github.com/NorthPay-Payments/Test-Repo/pull/11) · [Contract freeze PR](https://github.com/NorthPay-Payments/Test-Repo/pull/81) · [Diagrams](../diagrams/architecture.md)
- Built the core pipeline: Gemini test generation with code checks on every reply, a network-isolated sandbox, a pytest runner with changed-line coverage, and a generated-tests patch for the orchestrator. Iterated the prompt from v1 to v5; v5 removed 6 false alarms in 15 correct runs. [Generation PR](https://github.com/NorthPay-Payments/Test-Repo/pull/35) · [Sandbox PR](https://github.com/NorthPay-Payments/Test-Repo/pull/38) · [Prompt v5 PR](https://github.com/NorthPay-Payments/Test-Repo/pull/69)
- Ran the live evaluation on the tagged release: 15/15 seeded defects in Team 3's synthetic NP-101 to NP-103 fixtures detected, 15/15 correct changes passed, about 3,500 tokens and 6 seconds per run against a 20,000-token, 120-second budget; red-team tickets RT-1, RT-3 and RT-4 caught in 3/3 runs each. [Evaluation PR](https://github.com/NorthPay-Payments/Test-Repo/pull/83)
- Set the team's quality practice: hand mutation testing on every decision-logic PR before merge, with surviving mutants killed by new tests or explained, in a CI of about 1,800 tests with Ruff, Bandit and Gitleaks. [Mutation policy PR](https://github.com/NorthPay-Payments/Test-Repo/pull/27)

### Contribution evidence for Nicholas Taormina (Product Owner, Sprint 3 Scrum Master)

Written by the Tech Lead from the sprint plans and PR history while Nicholas was unavailable. Nicholas should review it before using it on a personal resume.

- Owned the Tester's backlog and priorities as Product Owner and ran Sprint 3 as Scrum Master, the sprint that froze the contract with Team 4 and delivered the security guardrails. [Backlog](../backlog/BACKLOG.md) · [Sprint 3 plan](../sprints/sprint-3/planning.md)
- Story owner for the verdict rules (S2.3: how results map to statuses for the orchestrator) and budget enforcement (S0.8: token and time limits), and opened the card-number logging detection PR for red-team ticket RT-1 (S4.3), with the implementation shared with the Tech Lead. Live runs on the tagged release averaged about 3,500 tokens and 6 seconds against the enforced 20,000-token, 120-second budget, and RT-1 was caught in 3/3 runs. [Verdict PR](https://github.com/NorthPay-Payments/Test-Repo/pull/36) · [Budget PR](https://github.com/NorthPay-Payments/Test-Repo/pull/75) · [Card logging PR](https://github.com/NorthPay-Payments/Test-Repo/pull/77)
- Drafted the team's AI-Assisted Development Report from the AI usage log. [AI report PR](https://github.com/NorthPay-Payments/Test-Repo/pull/71)

### Contribution evidence for Gueris Arriaza

**Personal wording pending Gueris’s confirmation.** The linked PRs verify the contribution areas. Confirm the exact division of work before using these bullets individually.

- Implemented acceptance-criteria injection checks and contributed Builder dependency screening so flagged inputs stop before model generation. [Criteria guardrail PR](https://github.com/NorthPay-Payments/Test-Repo/pull/76) · [Dependency screening PR](https://github.com/NorthPay-Payments/Test-Repo/pull/74)
- Contributed secret scanning and Bandit-based static analysis to the Tester, including masked findings and changed-line classification. [Secret scanning PR](https://github.com/NorthPay-Payments/Test-Repo/pull/17) · [Static analysis PR](https://github.com/NorthPay-Payments/Test-Repo/pull/18)
- Contributed a fix that distinguishes generated-test crashes from product failures, so a test-code error can surface as inconclusive instead of a product defect. [Failure attribution PR](https://github.com/NorthPay-Payments/Test-Repo/pull/78)

## Portfolio evidence

| Discussion topic | Evidence |
| --- | --- |
| Project overview and quick start | [README](../../README.md), [setup](../../README.md#setup), [results](../../README.md#results) |
| Architecture and trust boundaries | [Tester ADD](../design/TESTER_ADD.md), [context DFD](../diagrams/dfd-level0.md), [detailed DFD](../diagrams/dfd-level1.md), [capability and technology views](../diagrams/architecture.md), [Tester sequence](../diagrams/sequence-tester.md) |
| Demo and reproducibility | [Offline replay guide](../demo/BACKUP_DEMO.md), [evaluation runner and reports](../../evaluation/README.md) |
| Quality and red-team evidence | [Seeded and correct fixture outcomes](../../evaluation/results/2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row), [Tester-side red-team outcomes](../../evaluation/results/2026-12-11-sprint3.md#l6-the-testers-side-of-the-red-team-tickets) |
| Architecture decisions | [ADR collection](../adr/), [Team 4 contract shape](../adr/0006-adopt-team4-contract-shape.md), [Artifacts, generated tests, and budget](../adr/0007-artifacts-generated-tests-and-budget.md) |
| Engineering process | [Backlog](../backlog/BACKLOG.md), [Sprint 1 retrospective](../sprints/sprint-1/retro.md), [Sprint 2 retrospective](../sprints/sprint-2/retro.md), [AI usage log](../../AI_LOG.md) |
| License | [Repository license](../../LICENSE) |

## What we would do next

Run the Tester on the instructor's seeded branches once the exact revisions and expected defect-to-criterion mappings are available. The current 30-run result repeats three Team 3 synthetic fixtures. Evaluate the same instructor cases on pinned Tester versions where the input revisions can be reproduced, record detection and false alarms separately, and keep unmeasured comparisons open. [L5 comparison method](../../evaluation/results/2026-12-10-golden-tickets.md#sprint-4-and-instructor-branches)

For integration, verify how the manager routes a Tester defect or guardrail result in a controlled handoff. Team 4's recorded workflow blocked all four original red-team tickets at intake, so that evidence covers the upstream decisions. [Team 4 audit evidence in PR #86](https://github.com/NorthPay-Payments/Test-Repo/pull/86)

## Pending portfolio artifacts

- **Three-minute demo video or GIF.** The offline replay guide is available. No finished recording was found.
- **Secret-scan evidence: captured.** Gitleaks found no leaks in the full history on 2026-12-11 ([scan record](../../evaluation/results/2026-12-11-secret-scan.md)). If the submitted revision is later, add its scan there.
