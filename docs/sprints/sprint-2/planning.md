# Sprint 2 planning: Build the agent

**Sprint goal:** The Tester passes all contract tests on mock inputs and handles golden ticket NP-101 (brief §7.3), and the Tester's section of the Architecture Design Document is submitted in Week 9.

**Scrum Master:** Gueris Arriaza · **Product Owner:** Nicholas Taormina

## Required priority stories

Owners proposed by Ryan Fagan on 2026-12-08, pending the Scrum Master's and the team's agreement. Each owner opens the PR for their story; anyone may review.

| Story | Points | Owner |
| --- | --- | --- |
| S6.2 Tester section of the Architecture Design Document | 3 | Gueris Arriaza (#19) |
| S2.1 Write scope, branch and commit checks | 3 | Ryan Fagan |
| S1.1 Parse EARS acceptance criteria | 5 | Gueris Arriaza (#16) |
| S4.1 Secret scanning | 3 | Gueris Arriaza (#17) |
| S4.2 Static analysis | 2 | Gueris Arriaza (#18) |
| **Total** | **16** | |

## Remaining proposed stories

| Story | Points | Owner |
| --- | --- | --- |
| S1.2 Generate safe tests from criteria | 8 | Ryan Fagan |
| S2.2 Run tests and measure changed-line coverage | 5 | Nicholas Taormina |
| S2.3 Verdict and defect list | 5 | Nicholas Taormina |
| S2.4 Golden ticket NP-101 end to end | 3 | Whole team, once S1.2, S2.2 and S2.3 land |
| **Total** | **21** | |

## Sprint commitment

- Sprint 1 velocity: 18–23 points, pending final confirmation.
- Required priority stories: 16 points.
- Remaining proposed stories: 21 points.
- Total available backlog: 37 points.
- Proposed Sprint 2 commitment: approximately 20–23 points, subject to team capacity and agreement.

## Carried over from Sprint 1

- S0.6 Team 4 entry point (3 points, Ryan Fagan): done 2026-12-08. #22 fixed the pip-install config bug Team 4 found, and Team 4 confirmed T0.6.2. Counts toward Sprint 2.
- S0.3 Agree and freeze contract v1.0 (3 points, Ryan Fagan): waiting on Team 4's ADR 0001: condition 5 (a real verdict on an uncommitted patch, shown once S2.2 measures changed lines), condition 6 (Team 2's `repair_context`) and the envelope version.

## Capacity and risks

- Gueris Arriaza: Increased availability this week.
- Ryan Fagan: TBD.
- Nicholas Taormina: TBD.

The Architecture Design Document is prioritized due to the Week 9 deadline. Secret scanning and static analysis are required security checks and will no longer be treated as stretch stories.

S1.1 has been implemented locally but is pending integration and PR review.

Completing all 37 points may exceed team capacity based on Sprint 1 velocity. The remaining stories will be prioritized based on dependencies, available capacity and progress toward the NP-101 exit criterion.

If the team cannot complete the required dependencies for NP-101 within Sprint 2, this will be raised as a sprint risk.

Final story commitments and assignments are pending team agreement.