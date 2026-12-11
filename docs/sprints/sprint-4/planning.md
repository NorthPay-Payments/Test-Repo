# Sprint 4 planning: Harden and ship

Prepared 2026-12-11 by Ryan Fagan (Scrum Master, Sprint 4). Decisions are dated; the one line marked **[TEAM]** is still open.

**Commitment (decided 2026-12-11 by the Scrum Master):** 22 points, of which 11 are already done (L6 and L8, finished early in Sprint 3, and L2, finished on 2026-12-11; counted here, as S2.4 was in Sprint 3). The other 11 are small or waiting: L1 waits on Team 2's Builder, L5's Sprint 4 row runs on our own seeded fixtures, and L9 needs a few hours. No cut for exams: cutting would only drop graded items.

**Sprint goal (project plan §4):** ship. A final demo in Week 14 that runs on a fresh `v1.0.0` install, the Sprint 4 row of the seeded-defect comparison, and final documents that match the code.

**Scrum Master:** Ryan Fagan (the rotation starts its second round) · **Product Owner:** Nicholas Taormina

## Capacity

| Sprint | Completed points |
| --- | --- |
| 2 | 37 |
| 3 | 17 |
| **Average** | **27** |

The plan (§5) commits the average of the last two sprints. R14 asks for reduced capacity in Sprint 4; at 22 points, with half already done, the sprint is limited by other teams, not by our time. Features are frozen at the end of Week 13 and the demo is rehearsed the week before.

## Proposed items, in order

| Order | Item | Points | State on 2026-12-11 | What is left |
| --- | --- | --- | --- | --- |
| — | ~~L6 Red-team tickets through the full system~~ | ~~4~~ | **Done early** (#85, #86) | Nothing. Counts in Sprint 4 |
| — | ~~L8 AI-Assisted Development Report~~ | ~~4~~ | **Done early** (#71) | Recount `AI_LOG.md` entries and names at the final submission |
| — | ~~L2 NP-102 and NP-103~~ | ~~3~~ | **Done** (#64, #66, #69, #80, #83, #93) | Nothing. An intermittent duplicate payment on NP-102 is a flaky test: the verdict is inconclusive and Team 4 asks a human, with the criterion named. Known gap: it needs a generated test that sends concurrent retries |
| 1 | L5 Seeded-defect detection, Sprint 3 vs Sprint 4 | 4 | Sprint 3 row done (#82, #83) | Fill in the Sprint 4 row on our own seeded fixtures, run on `v1.0.0` and on the final version (#25). We do not have the instructor's seeded branches and expect them only on presentation day (decided 2026-12-11); the report says so. If they arrive in time, add them as a separate row |
| 2 | L9 Final README, diagrams and resume pack | 4 | Mostly done (#87, #88, #89) | **Ours, now:** Gueris confirms his resume wording; capture the Gitleaks result for the submitted revision; update the resume pack's "pending artifacts" (the board export now exists). **After L1:** replace the "three-agent run pending" wording with the result |
| 3 | L1 Integrate with Team 4's orchestrator | 3 | Tester side done; Team 4's manager calls it live | A full three-agent run of a golden ticket. It waits on Team 2's Builder: in Team 4's latest real run (Govern-Repo `c5cdb65`) the Builder blocked NP-101 to NP-103 itself, so nothing reached the Tester. Close #24 when it runs. If it has not run by the Week 13 date, the demo is our own (see below) and #24 records why |
| | **Total** | **22** | 11 done | 11 left |

**Not proposed:**

- **S0.9 Flag injection in the Builder's diff (3 pts).** Stretch only: take it if L5 and L9 finish early. Risk R4 stays open otherwise.
- **S3.2 Send surviving mutants back to the model (3 pts).** Drop: it needs S3.1, which was cut.

**If another team does not deliver:** L1 is the only item that can miss, and it has a fallback above. Nothing we own is at risk.

## The final demo (Week 14)

- **Our demo:** `docs/demo/LIVE_DEMO.md` (#91). NP-101 correct and seeded, then the red-team tickets, on a fresh `v1.0.0` install.
- **If the other teams do not finish (decided 2026-12-11):** our demo above is the final demo. If the three-agent run works by the Week 13 date, it is shown first and our demo follows.
- **If the live model is unavailable:** the offline backup demo (#72).
- **Rehearsal:** in Week 13, on the machine used for the demo, including the setup #91 lists (Gitleaks on the WSL path).

## Open questions for the team

1. ~~The instructor's seeded branches (L5).~~ **Decided 2026-12-11:** we do not have them and expect them only on presentation day. L5's Sprint 4 row uses our own seeded fixtures, and says so.
2. **[TEAM] The Week 13 date.** After it, the final demo is our own and the documents say the three-agent run did not finish.

## Improvement from the Sprint 3 retro

Keep the Test-Agent board current: each item moves when its pull request opens and when it merges. Owner: Ryan Fagan. Measure: at the Sprint 4 review, every merged item is Done on the board with no catch-up edits that day.

## Risks this sprint

- **R14 Exams and fixed dates:** the Week 14 demo cannot move. Mitigation: features frozen at the end of Week 13, rehearsal the week before.
- **R15 Integration depends on Teams 2 and 4:** the three-agent run may not finish. Mitigation: our own demo (`LIVE_DEMO.md`) is the final demo if they do not finish, and the backup demo (#72) covers a failed live model.
- **L5 inputs:** the instructor's branches will likely arrive only on presentation day. Mitigation: the Sprint 4 row uses our own seeded fixtures and says so; the instructor's results, if run on the day, are reported apart.

## Owners

Agreed 2026-12-11.

| Item | Owner | What they finish |
| --- | --- | --- |
| L5 Sprint 4 detection row | Gueris Arriaza (Quality Lead), with Ryan | Run our seeded fixtures on the final version and write up the row (he wrote the Sprint 3 baseline, #82) |
| L9 Final documents | Gueris Arriaza and Ryan Fagan | Each finishes his own part: Gueris the README and ADD (#87) and his resume bullets; Ryan the diagrams, the resume pack's pending list and the Gitleaks evidence (#88, #89) |
| L1 Three-agent run | Nicholas Taormina (Product Owner) | Follow up with Teams 2 and 4 at the Scrum of Scrums until the Week 13 date |
| Final demo | Ryan Fagan (Scrum Master) | Rehearse `docs/demo/LIVE_DEMO.md` in Week 13 (#91) |
