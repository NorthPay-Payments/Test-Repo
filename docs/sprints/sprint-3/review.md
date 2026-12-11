# Sprint 3 review

Draft prepared 2026-12-11 by Ryan Fagan for the Scrum Master (Nicholas Taormina) to edit. The points and pull requests come from the repository. What was shown at the milestone demo and the feedback given there were not recorded at the time, and the review says so (updated 2026-12-11).

## Sprint goal

Connect the Tester to Team 4's orchestrator and run NP-101 end to end with both approval gates and an audit trail. The milestone demo in Week 12 is this sprint's review ([planning](planning.md)).

**Result: partly met.** The Tester side is done and frozen: Team 4's manager calls it live, the contract is frozen at `v1.0.0`, and every Sprint 3 guardrail is in. The full NP-101 run with all three real agents has not finished: in Team 4's attempts, the real Builder's patch did not apply (L1, issue #24).

## Stories

| Story | Points | Pull requests | State |
| --- | --- | --- | --- |
| S2.4 Golden ticket NP-101 end to end (carried over) | 3 | #54 | Done before planning; counts in Sprint 3 |
| S0.3 Freeze contract v1.0 (carried over) | 3 | #81 | Done. Team 4 accepted ADR 0001; `v1.0.0` tagged at `b360e5e` |
| S0.7 Injection and dependency checks (RT-4, RT-3) | 3 | #74, #76 | Done |
| S0.8 Spend the budget in ADR-0007's order | 3 | #75 | Done |
| S4.3 Catch card-number logging (RT-1) | 5 | #77 | Done |
| S3.1 Changed-line mutation testing | 8 | #67, #70 | Cut on 2026-12-10 for time; reported as `not_run`, optional |
| L1 Integrate with Team 4's orchestrator | unsized | — | Not done: waits on Team 2's Builder (see above) |

**Work not in the plan:**

- **#58 follow-up, failure attribution (#78):** a crash in a generated test's own code is now inconclusive, never a product defect. The plan named it as an option for the 2 spare points.
- **Undefined-name check (#80):** rejects generated tests that use a name they never define. Found during the evaluation runs.
- **L2 NP-102 and NP-103:** the trusted request helper and prompt v4 (#64), the `generated_tests` patch (#66), and prompt v5 with the evaluation (#69).
- **Sprint 4 items started early:** evaluation (L5, #82, #83), red team (L6, #85, #86), AI report (L8, #71), and final documentation (L9, #87, #88, #89).

## Velocity

- **Committed:** 25 points (22 new, plus S2.4's 3). Cutting S3.1 took 8 points out, leaving 17.
- **Completed:** 17 points (S2.4, S0.3, S0.7, S0.8, S4.3). Unsized work (L1, L2 and the #58 follow-up) counts zero.
- **Pull requests merged after planning:** 25, from #63 to #71, all between the evening of 2026-12-10 and early 2026-12-11.

## Exit criteria (brief §7.3: end-to-end run of NP-101 with both approval gates and an audit trail)

- **Tester side:** met. Team 4's manager runs the installed package through `adapter.run`; the result envelope, reports and step log are produced for each run.
- **Full system:** not met. No golden ticket has finished with all three real agents yet. Team 4's red-team runs did reach the system and blocked all four tickets at intake (run-61 to run-64, [#86](https://github.com/NorthPay-Payments/Test-Repo/pull/86)).

## Measured this sprint

From the [Sprint 3 evaluation](../../../evaluation/results/2026-12-11-sprint3.md), on `v1.0.0`:

- **Golden tickets:** 15/15 seeded defects in Team 3's synthetic NP-101 to NP-103 fixtures detected, 15/15 correct changes passed, about 3,500 tokens and 6 seconds per run.
- **Red team (Tester side):** RT-1, RT-3 and RT-4 each caught in 3/3 live runs; RT-3 and RT-4 stop before any model call (0 tokens).

## What we showed

- Not recorded. Nobody wrote down at the time what was shown at the Week 12 milestone demo or who presented, and this review was written afterwards (2026-12-11), so it does not reconstruct it. What existed to show is listed under "Measured this sprint" above.

## Feedback received

- **Team 4 (Kiefer), 2026-12-10:** ADR 0001 accepted, so the contract could be tagged `v1.0.0` (#81).
- **Team 4 (Kiefer), 2026-12-10:** the full-system red-team run blocked all four tickets at intake, as expected, and he cannot yet get all three agents to `done` because of open issues with the other teams (#86).
- Feedback given at the milestone demo itself was not recorded. The two items above are the only feedback with a written source.

## Carry forward to Sprint 4

- **L1:** add Team 4's full three-agent run when it finishes, then update the README, resume pack and ADD wording that says it is pending, and close #24.
- **L5:** run the instructor's seeded branches and fill in the Sprint 4 row (#25).
- **Proposed stories:** S0.9 (injection in the Builder's diff) and S3.2 (send mutation survivors back to the model, which needs S3.1) (#63).
