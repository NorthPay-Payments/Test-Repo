# Sprint 3 retrospective

Draft written 2026-12-11 by Ryan Fagan from the suggested topics below, for the team to confirm or change. Facilitator: Nicholas Taormina (Scrum Master, Sprint 3).

## Start

- **Merge each story when it is done,** not at the end of the sprint. Small pull requests merged the same day surface integration problems while there is still time to fix them.
- **Keep the board current as work happens:** move an item when its pull request opens and again when it merges. Until 2026-12-11 the board held only the four epics.
- **Say who is editing a shared document before starting.** #87 and #88 both rewrote the diagrams and the ADD and both took AI_LOG entry 166.

## Stop

- **Merging everything in one burst.** Sprint 2's retro said this too, and it happened again: 25 pull requests in one night.
- **Rebuilding sprint records after the fact.** The board, this review and this retro were all filled in at the end from pull requests.

## Continue

- **Mutation testing on decision-logic pull requests.** It found 14 real gaps in S0.8 and 6 in S4.3, each killed with a test.
- **Cutting early.** Cutting S3.1 on the first day let every other committed story finish.
- **Claiming only what we measured.** The 15/15 result is stated as Team 3's own fixtures, and the full three-agent run as not finished.

## One improvement for the next sprint

- **Improvement:** keep the Test-Agent board current: each item moves when its pull request opens and when it merges.
- **Owner:** Ryan Fagan (Scrum Master, Sprint 4)
- **Measure:** at the Sprint 4 review, every merged story is Done on the board with no catch-up edits that day.

## Follow-up on Sprint 2's improvement

Sprint 2's improvement: before telling another team to install or reinstall, run NP-101 (correct and seeded change) through a fresh `pip install` and `adapter.run` on a copy of Target_Repo. Measure: in Sprint 3, no bug reported by another team that this run would have caught.

- **Did it work? Partly.** No other team reported a Tester bug in Sprint 3 that this run would have caught. But we did not run the fresh `pip install` before tagging `v1.0.0`: the evaluation ran from the source tree. Done on 2026-12-11 after this retro: a fresh virtual environment on WSL2, `pip install` of the `v1.0.0` tag from GitHub, then NP-101 through `adapter.run` on a copy of Target_Repo with Gemini. The correct change returned `succeeded` (3,449 tokens, 12.5 s) and the seeded change `failed` / `defects_found` (3,430 tokens, 5.1 s), the same verdicts as the source-tree evaluation.

## Suggested topics

- **Merging came in one burst again.** Sprint 2's retro said to stop merging everything at the end. In Sprint 3, all 25 pull requests merged between the evening of 2026-12-10 and early 2026-12-11.
- **Cutting early kept the sprint whole.** S3.1 (8 points) was cut on the first day of work, and every other committed story finished.
- **Mutation testing kept finding real gaps.** 14 on S0.8's modules and 6 on `card_logging.py`, each killed with a test (AI_LOG entries 143, 147). On #78, review with real pytest found three failure cases that were still unattributed; two were fixed before merge.
- **Integration depends on other teams.** The sprint goal needed Team 2's Builder and Team 4's orchestrator; the Tester side was ready, but the full run did not finish (L1).
- **Two pull requests touched the same files.** #87 and #88 both updated the diagrams and the ADD, and both took AI_LOG entry 166, so one had to be merged into the other.
