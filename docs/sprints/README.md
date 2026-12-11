# Sprint artifacts

Keep one folder per sprint (`sprint-0/`, `sprint-1/`, …), each containing:

- `planning.md`: sprint goal, committed stories (points), capacity
- `board-YYYY-MM-DD.png`: board snapshots (epic → story → task, status, owner)
- `burndown.png` or a velocity row in the table below
- `review.md`: what was demoed to the other teams and the client, and the feedback
- `retro.md`: start / stop / continue, plus **one** improvement to track next sprint

## Board

[Test-Agent board](https://github.com/orgs/NorthPay-Payments/projects/8) (GitHub Projects, linked to this repository): every epic, story and task with its status, owner, sprint and points. Fields: Level (epic, story, task, or an epic-level item L1–L9), Epic, Sprint #, Status, Owner, Parent and Estimate (story points).

**Created late, and said so.** Until 2026-12-11 the board held only epics E1–E4; stories and tasks were tracked in [BACKLOG.md](../backlog/BACKLOG.md) and the sprint plans. On 2026-12-11 the remaining items were added from those files: owners from the sprint plans, status from the sprint reviews. Task owners were not recorded separately, so each task shows its story's owner. There are no board snapshots from Sprints 1 and 2.

## Velocity

| Sprint | Committed pts | Completed pts | Notes |
| --- | --- | --- | --- |
| 0 | | | |
| 1 | 23 | 17 | S0.6 done in Sprint 2; S0.3 carried over (see `sprint-1/review.md`) |
| 2 | ~20–23 (proposed; no final number recorded) | 37 | Includes S0.6 from Sprint 1; S2.4 and S0.3 carried into Sprint 3 (see `sprint-2/review.md`) |
| 3 | 25 (17 after S3.1, 8 pts, was cut) | 17 | S2.4, S0.3, S0.7, S0.8, S4.3. L1 not done (waits on Team 2's Builder); unsized L2 and the #58 follow-up count zero (see `sprint-3/review.md`) |
| 4 | 22 | 19 | As of 2026-12-11: L6, L8, L2, L9 and L5. L1 (3) counts zero unless the three-agent run finishes before the review ([board export](sprint-4/board-2026-12-11.md)) |

Completed points per sprint (Sprint 2's commitment was never recorded, so only completed points are charted):

```mermaid
xychart-beta
    title "Completed story points per sprint"
    x-axis ["Sprint 1", "Sprint 2", "Sprint 3", "Sprint 4"]
    y-axis "Story points" 0 --> 40
    bar [17, 37, 17, 19]
```

## Retro template

```markdown
# Sprint <n> retrospective (<date>)
Facilitator: <Scrum Master>
- Start:
- Stop:
- Continue:
- Improvement we will track next sprint (owner, measure):
- Last sprint's improvement — did it work?
```
