# NorthPay Tester Agent resume pack

CSCI-665 Multi-Agent SDLC Architecture capstone · Team 3 · Simulated payments system

**Team size:** Three contributors. Nicholas Taormina (Product Owner), Ryan Fagan (Tech Lead), and Gueris Arriaza (Quality Lead). [Project roles](../plan/PROJECT_PLAN.md#2-stakeholders-and-roles)

## Project summary

Team 3 built a Python Tester Agent that verifies Builder changes against acceptance criteria. It validates task envelopes, guards the input to model-assisted test generation, runs generated and existing tests in a network-isolated Linux workspace copy, and reports changed-line coverage, defects and a generated-tests patch. Team 4's orchestrator owns approval, routing and merges.

## Resume bullets

These bullets describe shared project outcomes. Each contributor should confirm and name their own work before adapting a bullet for a personal resume.

- Built a contract-driven Tester Agent for a simulated payments SDLC, combining Gemini test generation with pytest, changed-line coverage and structured reports that trace defects to acceptance criteria. [Tester ADD](../design/TESTER_ADD.md)
- Integrated the Tester through a versioned Python adapter and returned generated tests as a patch for the orchestrator's approval workflow. Team 4's manager calls it live; the full three-agent run is pending. [Frozen interface](../../contracts/TESTER_CONTRACT.md) · [Team 4 integration notes](../design/TESTER_ADD.md#9-human-approval-and-team-4-integration)
- Evaluated three synthetic payment tickets in 30 live runs on the tagged Tester release. Detected all 15 seeded cases on the expected criterion and passed all 15 correct cases. [Tagged evaluation](../../evaluation/results/2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row)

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

For integration, verify how the manager routes a Tester defect or guardrail result in a controlled handoff. Team 4's recorded workflow blocked all four original red-team tickets at intake, so that evidence covers the upstream decisions. [Team 4 audit evidence in open PR #86](https://github.com/NorthPay-Payments/Test-Repo/pull/86)

## Pending portfolio artifacts

- **Three-minute demo video or GIF.** The offline replay guide is available. No finished recording was found.
- **Board export.** No completed export was found.
- **Clean secret-scan evidence for the final submission revision.** The [CI workflow](../../.github/workflows/ci.yml) includes a Gitleaks history scan. The final scan result still needs to be captured for the revision being submitted.
