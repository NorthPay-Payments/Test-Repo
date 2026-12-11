# Sprint 4 planning: Harden and ship

Draft prepared 2026-12-11 by Ryan Fagan (Scrum Master, Sprint 4) for the team to agree at planning. Lines marked **[TEAM]** need a decision only the team can make.

**Proposed commitment:** 22 points, of which 8 are already done (L6 and L8, finished early in Sprint 3 and counted here, as S2.4 was in Sprint 3). That leaves 14 points of new work, 5 under the average of 27, because of end-of-term exams (risk R14).

**Sprint goal (project plan §4):** ship. A final demo in Week 14 that runs on a fresh `v1.0.0` install, the Sprint 4 row of the seeded-defect comparison, and final documents that match the code.

**Scrum Master:** Ryan Fagan (the rotation starts its second round) · **Product Owner:** Nicholas Taormina

## Capacity

| Sprint | Completed points |
| --- | --- |
| 2 | 37 |
| 3 | 17 |
| **Average** | **27** |

The plan (§5) commits the average of the last two sprints. R14 asks for reduced capacity in Sprint 4, so the proposal is 22, with features frozen at the end of Week 13 and the demo rehearsed the week before.

## Proposed items, in order

| Order | Item | Points | State on 2026-12-11 | What is left |
| --- | --- | --- | --- | --- |
| — | ~~L6 Red-team tickets through the full system~~ | ~~4~~ | **Done early** (#85, #86) | Nothing. Counts in Sprint 4 |
| — | ~~L8 AI-Assisted Development Report~~ | ~~4~~ | **Done early** (#71) | Recount `AI_LOG.md` entries and names at the final submission |
| 1 | L5 Seeded-defect detection, Sprint 3 vs Sprint 4 | 4 | Sprint 3 row done (#82, #83) | Get the instructor's seeded branches, run them on `v1.0.0` and on the final version, and fill in the Sprint 4 row (#25) |
| 2 | L9 Final README, diagrams and resume pack | 4 | Mostly done (#87, #88, #89) | Remove "pending" wording once L1 is settled; Gueris confirms his resume wording; capture the Gitleaks result for the submitted revision; update the resume pack's "pending artifacts" (the board export now exists) |
| 3 | L2 NP-102 and NP-103 | 3 | Run live on our fixtures (#64, #66, #69, #80, #83) | The duplicate-payment rule: on NP-102, an intermittent duplicate payment is a defect for human review, not a flaky test to ignore. Nothing implements or tests it yet |
| 4 | L1 Integrate with Team 4's orchestrator | 3 | Tester side done; Team 4's manager calls it live | A full three-agent run of a golden ticket. It waits on Team 2's Builder: in Team 4's latest real run (Govern-Repo `c5cdb65`) the Builder blocked NP-101 to NP-103 itself, so nothing reached the Tester. Close #24 when it runs, or record why it did not |
| | **Total** | **22** | 8 done | 14 left |

**Not proposed:**

- **S0.9 Flag injection in the Builder's diff (3 pts).** Stretch only: take it if L5 and L9 finish early. Risk R4 stays open otherwise.
- **S3.2 Send surviving mutants back to the model (3 pts).** Drop: it needs S3.1, which was cut.

**If capacity is short, cut from the bottom:** L1 first (it depends on other teams), then L2's duplicate-payment rule. Keep L5 and L9: both are graded.

## The final demo (Week 14)

- **Script:** `docs/demo/LIVE_DEMO.md` (#91, open). NP-101 correct and seeded, then the red-team tickets, on a fresh `v1.0.0` install.
- **Fallback:** the offline backup demo (#72), if the live model or Team 4's system is unavailable.
- **Rehearsal:** in Week 13, on the machine used for the demo, including the setup #91 lists (Gitleaks on the WSL path).
- **Full system:** if Team 2's Builder still cannot finish NP-101, ask Team 4 whether its fake Builder can apply our NP-101 patches, so the Tester can still be shown inside the orchestrator. Label it as a stand-in.

## Open questions for the team

1. **[TEAM] The instructor's seeded branches (L5).** Do we have them? If not, the Product Owner asks the instructor this week: the exact revisions and the expected defect for each, so detection and false alarms can be scored per criterion.
2. **[TEAM] The duplicate-payment rule (L2).** Build it this sprint (3 pts), or record it as a known gap and cut it?
3. **[TEAM] L1 deadline.** Agree a date in Week 13 after which the demo uses the stand-in Builder and the documents say the three-agent run did not finish.
4. **[TEAM] Commitment.** 22 points as proposed, or fewer for exams?

## Improvement from the Sprint 3 retro

Keep the Test-Agent board current: each item moves when its pull request opens and when it merges. Owner: Ryan Fagan. Measure: at the Sprint 4 review, every merged item is Done on the board with no catch-up edits that day.

## Risks this sprint

- **R14 Exams and fixed dates:** the Week 14 demo cannot move. Mitigation: features frozen at the end of Week 13, rehearsal the week before.
- **R15 Integration depends on Teams 2 and 4:** the three-agent run may not finish. Mitigation: the standalone demo, the backup demo (#72) and the stand-in Builder.
- **L5 inputs:** without the instructor's branches, the Sprint 4 row stays empty. Mitigation: ask now; if they do not arrive, report the Sprint 4 row on our own seeded catalogue and say so.

## Owners

**[TEAM]** to agree at planning. Suggested: L5 and L2 Gueris (Quality Lead), L9 and the demo Ryan, L1 Nicholas with Team 4.
