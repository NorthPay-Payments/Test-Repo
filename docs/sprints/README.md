# Sprint artifacts

Keep one folder per sprint (`sprint-0/`, `sprint-1/`, …), each containing:

- `planning.md`: sprint goal, committed stories (points), capacity
- `board-YYYY-MM-DD.png`: board snapshots (epic → story → task, status, owner)
- `burndown.png` or a velocity row in the table below
- `review.md`: what was demoed to the other teams and the client, and the feedback
- `retro.md`: start / stop / continue, plus **one** improvement to track next sprint

## Velocity

| Sprint | Committed pts | Completed pts | Notes |
| --- | --- | --- | --- |
| 0 | | | |
| 1 | 23 | 17 | S0.6 done in Sprint 2; S0.3 carried over (see `sprint-1/review.md`) |
| 2 | ~20–23 (proposed; no final number recorded) | 37 | Includes S0.6 from Sprint 1; S2.4 and S0.3 carried into Sprint 3 (see `sprint-2/review.md`) |
| 3 | 25 (17 after S3.1, 8 pts, was cut) | 17 | S2.4, S0.3, S0.7, S0.8, S4.3. L1 not done (waits on Team 2's Builder); unsized L2 and the #58 follow-up count zero (see `sprint-3/review.md`) |
| 4 | | | |

Completed points per sprint (Sprint 2's commitment was never recorded, so only completed points are charted):

```mermaid
xychart-beta
    title "Completed story points per sprint"
    x-axis ["Sprint 1", "Sprint 2", "Sprint 3"]
    y-axis "Story points" 0 --> 40
    bar [17, 37, 17]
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
