# Sprint 3 retrospective

Template prepared 2026-12-11 by Ryan Fagan. **The answers are the team's to write**; the suggested topics below are facts from the repository to start the discussion. Facilitator: Nicholas Taormina (Scrum Master, Sprint 3).

## Start

- **[TEAM]**

## Stop

- **[TEAM]**

## Continue

- **[TEAM]**

## One improvement for the next sprint

- **Improvement:** **[TEAM]**
- **Owner:** **[TEAM]**
- **Measure:** **[TEAM]**

## Follow-up on Sprint 2's improvement

Sprint 2's improvement: before telling another team to install or reinstall, run NP-101 (correct and seeded change) through a fresh `pip install` and `adapter.run` on a copy of Target_Repo. Measure: in Sprint 3, no bug reported by another team that this run would have caught.

- **Did it work? [TEAM]**

## Suggested topics

- **Merging came in one burst again.** Sprint 2's retro said to stop merging everything at the end. In Sprint 3, all 25 pull requests merged between the evening of 2026-12-10 and early 2026-12-11.
- **Cutting early kept the sprint whole.** S3.1 (8 points) was cut on the first day of work, and every other committed story finished.
- **Mutation testing kept finding real gaps.** 14 on S0.8's modules and 6 on `card_logging.py`, each killed with a test (AI_LOG entries 143, 147). On #78, review with real pytest found three failure cases that were still unattributed; two were fixed before merge.
- **Integration depends on other teams.** The sprint goal needed Team 2's Builder and Team 4's orchestrator; the Tester side was ready, but the full run did not finish (L1).
- **Two pull requests touched the same files.** #87 and #88 both updated the diagrams and the ADD, and both took AI_LOG entry 166, so one had to be merged into the other.
