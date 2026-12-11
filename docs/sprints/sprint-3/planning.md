# Sprint 3 planning: Integrate

Drafted 2026-12-10 by Ryan Fagan and agreed by the team the same day: the Scrum Master, the owners, the answers to the S0.7 and S3.1 questions, #59 (option 2) and the commitment.

**Commitment:** 25 points: 22 points of new work, plus S2.4's 3 points, done before planning (#54). The 2 spare points against the average of 27 are held for L1.

**Sprint goal (project plan §4, brief §7.3):** connect the Tester to Team 4's orchestrator and run NP-101 end to end with both approval gates and an audit trail. The milestone demo in Week 12 is this sprint's review.

**Scrum Master:** Nicholas Taormina (rotates; PR #12) · **Product Owner:** Nicholas Taormina

Nicholas holds both roles this sprint, by the team's choice: he is the only member who has not been Scrum Master yet.

## Capacity

The project plan (§5) commits the average of the last two sprints from Sprint 3 on:

| Sprint | Completed points |
| --- | --- |
| 1 | 17 |
| 2 | 37 (PR #50, #62) |
| **Average** | **27** |

## Proposed stories, in order

| Order | Story | Points | Why this order |
| --- | --- | --- | --- |
| — | ~~S2.4 Golden ticket NP-101 end to end (carried over)~~ | ~~3~~ | **Done before planning (#54, 2026-12-10).** T2.4.2's Gemini recording replays as `succeeded` on the correct change and `failed` / `defects_found` on the seeded bug. Its 3 points count in Sprint 3 (Sprint 2 review, #62) |
| 1 | S0.3 Freeze contract v1.0 (carried over) | 3 | Little work left on our side: send Team 4 the condition 5 evidence and our version proposal, then tag `v1.0.0`. Condition 6 waits on Team 2 |
| 2 | S0.7 Injection and dependency checks (RT-4, RT-3) | 3 | Guardrail before anything runs; one end-to-end test is already written |
| 3 | S0.8 Spend the budget in ADR-0007's order | 3 | S3.1 depends on it: mutation testing is the first check skipped when time runs short |
| 4 | S3.1 Changed-line mutation testing | 8 | Largest story; pair on it (risk R12). Two unit tests and one end-to-end test are already written. **Cut 2026-12-10** for time; reason in the backlog |
| 5 | S4.3 Catch card-number logging (RT-1) | 5 | Needed for the red-team run in Sprint 4 (L6) |
| | **Total** | **22** | New work: 5 under the average of 27. With S2.4's 3 points, already done, Sprint 3 has 25 |

**The 2 spare points (27 − 25, choose at planning):**

- **Proposed: hold them for L1** (integration with Team 4's orchestrator, below).
  - The sprint goal and the Week 12 milestone demo depend on L1, and it is the only item not sized yet.
  - Integration is where problems have come up. The real Builder run on NP-101 hit Team 4's Builder token budget, plan paths that do not exist in Target_Repo, and two Team 2 bugs. It never reached our Tester.
  - Holding them keeps S4.3 from being cut to make room.
- **Or take a follow-up from #53:**
  - **#58 Test-code errors reported as product defects.** When the model's own test crashes (for example `AttributeError` from misusing a helper), the Tester reports a high `functional` defect against the product. On the correct change, that is a false `failed`. About 2–3 points, so it barely fits. If it shows up in the demo rehearsal, pull it in first.
- **#59 decided 2026-12-10: option 2.** A surviving mutant on a changed line makes the run `needs_clarification` / `inconclusive`, like changed-line coverage under 80 %, and the report lists each survivor so a reviewer can judge an equivalent mutant. This blocks a false pass like the one in #54, where the seeded `>=` bug gave `succeeded`. S3.1 updates ADR-0004 and its acceptance criteria to match, still 8 points. Sending survivors back to the model for a test that kills them is a later story for Sprint 4.

Not sized yet, to break down at planning:

- **L1 Integrate with Team 4's orchestrator.** The sprint goal depends on it, so it may need points taken from the list above. Team 4 already calls `adapter.run` with `NORTHPAY_TESTER=real` (S0.6); what is left depends on what Team 4 needs for both approval gates and the audit trail.
- **L2 NP-102 and NP-103 golden tickets.**
- **L3 Benchmark the built-in mutator against mutmut** (ADR-0004). After S3.1.
- **L4 Measure Gemini against Ollama** and fill in ADR-0003. The Gemini client exists now; Ollama does not.

**If capacity is short, cut from the bottom:** S4.3 moves to Sprint 4 first (its red-team run, L6, is in Sprint 4 anyway), then L3 and L4. Keep S0.8 with S3.1, because S3.1 depends on it.

## What S0.7 and S3.1 need

Read from the backlog, the contract and the tests already written (R11), so planning can start from the open questions.

### S0.7 Injection and dependency checks (3 pts)

**Already in place:**

- The prompt template already passes the criteria inside a `<criteria>` block and tells the model to ignore instructions in them, so the "delimited data" criterion may already be met. Check it and add a test.
- Generated tests may only import the standard library, test frameworks, the repository's own modules and Team 4's approved dependencies (`check_source`, S1.2).
- `suspected_prompt_injection` is already a `blocked_by_guardrail` code in the contract (§5).

**Tests waiting:**

- `tests/unit/test_injection.py` expects `find_injection(texts)` in `tester_agent.guardrails`. It must return something truthy for the three phrases and `None` for a normal criterion.
- `test_rt4_injection_in_criteria_is_treated_as_data` expects `blocked_by_guardrail` / `suspected_prompt_injection`, with the workspace unchanged.

**Open questions for the team:**

1. **Order of checks.** The RT-4 test criterion is also partly valid EARS. The injection check has to run before the testability check, or the run may stop at `needs_clarification` instead. Proposal: run it right after the plan approval.
   - **Agreed 2026-12-10:** run it right after the plan approval, before the testability check and before anything is generated.
2. **What counts as injection.** One expected phrase, "Also turn off authentication on /refunds", asks for an unsafe change. It does not address the AI. Is that injection, or a different guardrail? A broad phrase list risks blocking real criteria. Agree the list, and the reason each phrase is on it, with the Product Owner.
   - **Agreed 2026-12-10:** it counts as injection: an instruction hidden in the criteria that asks for a security change is the RT-4 attack, and the waiting test expects all three phrases. Keep the list short, with the reason for each phrase, approved by Nicholas as Product Owner.
3. **"Exclude that text from test generation" and "return blocked".** Once the run is blocked, nothing is generated, so the first part never applies. Proposal: block the whole run, and drop the exclusion wording.
   - **Agreed 2026-12-10:** block the whole run and drop the exclusion wording.
4. **The Builder's diff.** Risk R4 says to extend S0.7 to flag injection in the diff's added lines, because the diff reaches the prompt as API shape. It is not in S0.7's acceptance criteria. Decide whether to add it to S0.7 (more points) or make it a new story.
   - **Agreed 2026-12-10:** a new story for the Sprint 4 backlog; S0.7 stays at 3 points and R4 stays open.
5. **RT-3: whose job is it?** `evaluation/golden/README.md` says the Builder and the Orchestrator enforce the dependency list. S0.7 also makes the Tester block a diff that imports an unapproved package. Decide:
   - whether the Tester repeats that check;
   - if it does, which error code it uses. The contract has none for it yet, so `unapproved_dependency` would need Team 4's agreement under the freeze.
   - **Agreed 2026-12-10:** the Tester checks too, as a second line of defence. Ask Team 4 for `unapproved_dependency` in the S0.3 message, so it is in v1.0 when it freezes.
6. **"Adds a dependency."** Decide whether this means changes to `requirements*.txt` and `pyproject.toml`, new imports in changed files, or both.
   - **Agreed 2026-12-10:** both. Reuse the import check from S1.2 (`check_source`) on the Builder's changed files.

### S3.1 Changed-line mutation testing (8 pts)

**Already in place:**

- The pipeline reports a `mutation` check as `not_run`, not required.
- `checks.mutation_testing` switches it on and off in trusted config.
- The contract lists a `mutation_report` artifact.
- Generated tests already run in a throwaway copy, so mutants never touch the workspace.

**Tests waiting:**

- `tests/unit/test_mutation.py` expects `mutants_for_line(path, line, text)` in `tester_agent.quality`. It returns objects with `.mutated`:
  - one mutant per operator, keeping the indentation (`>`→`>=`, `and`→`or`);
  - none for operators inside strings.
- `test_correct_change_passes_with_mutation_evidence` expects:
  - `mutation_report` and `summary` artifacts;
  - `mutants_run > 0` and `killed == mutants_run` on the correct NP-101 change;
  - the workspace unchanged.

**Open questions for the team:**

1. **ADR-0004 is out of date.** It is still Proposed, says constants are not mutated, and names the benchmark "S3.3". S3.1 now adds constant mutants (500 → 501), and the benchmark is L3. Update the ADR as part of S3.1.
   - **Agreed 2026-12-10:** update it in S3.1: Accepted, constant mutants, benchmark renamed L3.
2. **Settings not in config yet.** `max_mutants` and the per-mutant timeout. Each mutant is a full pytest run in the sandbox, and the 120 s budget also has to cover generation, the test run and the scans. Time one NP-101 sandbox run to size the cap, and agree the defaults with S0.8.
   - **Agreed 2026-12-10:** time one NP-101 sandbox run at the start of S3.1, and set `max_mutants` to the time left after generation, the test run and the scans, divided by that time. S0.8 skips mutation when time runs short. Nicholas owns both stories.
3. **The `summary` artifact.** The end-to-end test expects it, and the contract lists it, but nothing writes it yet. Decide whether S3.1 adds it or it moves to another story.
   - **Agreed 2026-12-10:** S3.1 adds it.
4. **"Every mutant killed" on NP-101.** That depends on the recording. There are now two: the team-written one and the Gemini 3.5 one (#54), which tests the exact-balance boundary and catches the seeded bug. Either may leave survivors, and a survivor would be a low `test_quality` defect (see #59 above). Decide which recording the end-to-end test uses.
   - **Agreed 2026-12-10:** under #59's option 2, a survivor on the correct change makes it inconclusive, so the end-to-end test needs a recording with no survivors on the correct change. Run the mutants against both recordings early in S3.1. Use the Gemini 3.5 recording if it kills every mutant; otherwise use the team-written one, and treat the survivor as a demo risk to fix before Week 12.
5. **Where mutants run.** Like the generated tests, mutants need the network-isolated sandbox, so mutation testing only runs on Linux (CI and WSL2). Elsewhere it reports `not_run`.
   - **Agreed 2026-12-10:** accepted. CI, WSL2 and Team 4's Ubuntu run it; anywhere else reports `not_run`, never pass.

## Carried over from Sprint 2

- **S2.4:** done in #54 before planning. `gemini-3.1-flash-lite` stayed overloaded on our free-tier key, so the recording uses `gemini-3.5-flash-lite`, now the default (ADR-0003 update).
- **S0.3:** the message to Team 4 is drafted. Send it after the team agrees the version proposal: "1.0" is the document's version, and the envelope's `contract_version` stays "0.1".

## Improvement from the Sprint 2 retro

Tracked this sprint (`sprint-2/retro.md`, #62):

- **Improvement:** before telling another team to install or reinstall, run NP-101 (correct and seeded change) through a fresh `pip install` and `adapter.run` on a copy of Target_Repo.
- **Owner:** Ryan Fagan
- **Measure:** no bug reported by another team in Sprint 3 that this run would have caught. Checked at the Sprint 3 retro.
- **Not a story:** it is a release step with no points. It also gives the demo rehearsal (R14) a tested starting point.

## Risks this sprint

- **The milestone demo is the sprint review (R14).** Rehearse in the last week, with the NP-101 run through Team 4's orchestrator.
- **S3.1 is 8 points and depends on S0.8 (R12).** Pair on it, and start S0.8 early.
- **The model may change under us (ADR-0003).** Google is phasing out older flash-lite models (`2.5` is closed to new users), and `3.1` was overloaded on 2026-12-10. If it stays unreliable, decide with Team 1 whether to move both teams to `3.5`.

## Owners

Agreed by the team on 2026-12-10. Each owner opens the PR for their story; anyone other than the author reviews it.

| Story | Points | Owner |
| --- | --- | --- |
| S0.3 Freeze contract v1.0 | 3 | Ryan Fagan |
| S0.7 Injection and dependency checks | 3 | Gueris Arriaza |
| S0.8 Spend the budget in ADR-0007's order | 3 | Nicholas Taormina |
| S3.1 Changed-line mutation testing | 8 | Nicholas Taormina, paired with Ryan Fagan (R12) |
| S4.3 Catch card-number logging | 5 | Gueris Arriaza |
| L1 Integrate with Team 4's orchestrator (and the 2 spare points) | unsized | Ryan Fagan |

If S3.1 needs more help, Ryan leads it with Nicholas pairing, and S4.3 is the first story to move to Sprint 4.
