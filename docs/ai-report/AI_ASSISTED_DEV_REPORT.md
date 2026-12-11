# AI-Assisted Development Report: Team 3 (Tester Agent)

**CSCI-665 capstone, Section 9.** Team 3: Ryan Fagan (Tech Lead), Nicholas Taormina (Product Owner; Scrum Master, Sprint 3), Gueris Arriaza (Quality Lead; Scrum Master, Sprint 2).

**Status: draft for team review.** Drafted on 2026-12-10 with Claude Code from [`AI_LOG.md`](../../AI_LOG.md) (161 entries, numbered 1–168 at the last update, 2026-12-11). Every number below comes from the log, the repository or GitHub, and says where it comes from.

This report is about AI as our **tool**: how we used assistants to plan, design, build, test and document. The model inside the Tester at run time (Gemini) is part of the architecture and is covered in [the Tester's ADD section](../design/TESTER_ADD.md#runtime-ai-design); it appears here only where it taught us something about using AI.

## 1. Tool inventory and setup

| Tool and model | Mode | Who | Used for | Why we chose it |
| --- | --- | --- | --- | --- |
| Claude Code (Claude Opus 5.5) | VS Code extension, agent mode: reads the repo, runs commands, edits files, uses `gh` | Ryan | Most implementation, reviews of teammates' PRs, mutation runs, integration with Team 4, planning drafts, these documents | Works inside the repository, so it can run the tests and tools it writes against, not just suggest code. Plan: Claude Pro. |
| Claude (Opus 5.5) | Chat assistant with a code workspace | Nicholas | Repository skeleton, project plan, S2.3 verdict rules (walked through step by step), S0.8 budget guard, S4.3 card-number logging, PR descriptions | Pro plan. It is the model I currently use, and I personally believe it is the best model on the market. As Product Owner, I worked mostly in chat: I could attach the brief and teammates' drafts, get Markdown ready to paste into GitHub, and have a story walked through step by step. Its workspace clones our public repository and runs the suite, Ruff, Bandit and cosmic-ray itself, then hands back a patch that I apply, check and push. |
| ChatGPT (GPT-6.2) | Chat assistant | Gueris | Step-by-step TDD guidance (S0.5), Scrum planning, independent reviews of finished code and diagrams | ChatGPT Plus. Useful for step-by-step guidance, planning and reviewing code and diagrams. |
| Codex (GPT-6) | Coding assistant and workspace agent | Gueris | Secret scanner (S4.1), Bandit wrapper (S4.2), S1.1 criteria parsing, diagram refreshes, NP-101 fixtures | Works in the repository to inspect files, make changes and run checks. |

Supporting tools we used to **check** AI output, not to produce it: pytest and pytest-cov, Ruff, Bandit and Gitleaks (in CI and in the agent), cosmic-ray and hand-made mutants (mutation testing), GitHub's Mermaid rendering and VS Code's Markdown preview (diagrams).

Setup rules we followed: the Gemini key lives only in an environment variable and is never pasted into a chat (one key that was pasted was treated as leaked and replaced, entry 126); only synthetic data goes to any model; each team edits only its own repository, and other teams' repositories are read only (entry 12).

## 2. Workflow by stage

| Stage | Typical uses | Evidence |
| --- | --- | --- |
| Project planning | Draft the backlog with EARS criteria, technical risks, sprint plans and owners; list what is unclear in a story before building it | Entries 6, 31, 39, 44, 127 |
| Design and architecture | Read the other teams' repositories and propose the contract shape; ADRs; Mermaid DFDs, architecture and sequence views; DFD balance checks | Entries 9, 11, 21, 59–70, 110–114, 139 |
| Building the agent | Implement stories test-first, fix review findings, write the model client and the prompt | Entries 13–14, 34, 50–57, 83–89, 103, 119, 122, 126, 143, 147 |
| Integration with Team 4 | Package for `pip install`, reproduce Team 4's runs, fix what they found | Entries 43, 82, 129–131, 134–135 |
| Testing and evaluation | Tests ahead of stories, mutation testing of every decision-logic PR, live evaluation on golden tickets | Entries 41, 74–76, 88, 90, 104, 138 |
| Documentation | README, ADD, diagrams, sprint reviews, this report | Entries 3, 66, 125, 132, 139 |

**Planning: one worked example (entry 127).** Before Sprint 3 planning, Ryan asked Claude Code to "read through S0.7 (prompt injection) and S3.1 (mutation testing) and their tests that are already written ... list what each one needs and anything unclear in the backlog." It returned 11 open questions (for example, what a surviving mutant should do to the verdict). The team answered them at planning; one became issue #59 and was decided as option 2. We removed one thing it added: an estimate of the sandbox run time that nobody had measured.

**Design: one worked example (entry 9).** Asked to "look at the other repos and examine the full context", Claude Code read Team 4's orchestrator and found that it routes on `status` only. Our draft contract had a separate `verdict` field, so a `succeeded` result with `verdict: fail` would have gone straight to the merge gate. We reversed our own ADR-0005 and adopted Team 4's shape (ADR-0006). **The trade-off the AI missed:** it first proposed asking Team 4 to change, which would have been cleaner for us but expensive for the team that owns the schemas; integration is graded jointly, so we adapted instead.

**Building: one worked example (entries 83–87).** Claude Code wrote `check_source`, which rejects unsafe generated test code before it runs. It started as a denylist (forbidden imports and calls). A reviewer then found 8 bypasses, then 3 more, then 3 more, then 5 more, across four rounds (19 in total), each a different route to `os` or `__import__`. After the first round we switched to an allowlist; after the fourth we agreed that no static check of Python can be airtight, stopped iterating, and made the network-isolated sandbox (S2.2) the real protection, with `check_source` as a first filter.

**Integration: one worked example (entries 129–131).** Team 4 kept finding problems our CI did not: a missing packaged config, a Gitleaks version too old, tests that refunded payments that did not exist. All had the same cause: CI and our machines installed the development extras and used our fixtures. We asked Claude Code to run Team 4's exact setup ourselves (fresh virtual environment, `pip install` from GitHub, Gemini, `adapter.run` on Target_Repo). The first such run found that pytest was only a development dependency, so a plain install ran 0 tests. This became our Sprint 2 retrospective improvement: run Team 4's way before every release.

**Testing and evaluation: one worked example (entry 138).** We asked for "one evaluation run": NP-101 to NP-103, each with a correct and a seeded change, 5 runs each on live Gemini. It caught 15/15 seeded bugs, but 6 of 15 correct changes failed. Claude Code read every failing test and traced all 6 to one prompt rule that demanded a "rejected case" test for every criterion, even when no criterion said what that case returns, so the model invented outcomes. After fixing the rule (prompt v5), the same 30 runs gave 15/15 and 15/15. The [report](../../evaluation/results/2026-12-10-golden-tickets.md) states its limits.

**Documentation: what we wrote versus accepted.** Claude Code drafted most documents, including this one; we treated every draft as a proposal. Where the repository did not record something (committed points, demo feedback, retrospective answers), the drafts left it blank for the team rather than inventing it (entries 36, 125). Nicholas wrote the Product Owner decisions himself: the backlog priorities; his five review comments on PR #6 (changed-line coverage below 80 % is inconclusive, not fail; a Bandit Medium or High on an added line blocks; Sprint 2 cut from 41 to 32 committed points plus 5 stretch; new stories S6.1, S6.2, S0.7, S0.8 and S4.3; see the Sprint 1 review); and the rule that a required check with nothing in scope is inconclusive, which he changed in the AI's S2.3 code (entry 89). For S0.8 and S4.3 the AI listed the open rules as decisions for him to confirm instead of choosing them. Ryan wrote none of the documentation by hand. Claude Code drafted the README, the ADD section, the diagrams, the demo guide, the resume pack and this report; Ryan reviewed and corrected every draft and decided what each could claim. For example, he rejected renumbering merged AI_LOG entries, required the 15/15 detection result to be scoped to Team 3's own fixtures rather than the instructor's branches, kept "not finished" wording until Team 4 confirms a full three-agent run, and had every diagram arrow labelled after checking the brief's diagram rules (entries 166–167).

Gueris revised the Sprint 2 plan after Ryan's feedback and checked the stories and estimates.

## 3. Prompt gallery

Six prompts that changed how we worked. Each shows the first prompt, what went wrong, and the prompt that worked.

**1. Scope the request (Nicholas, entries 1–2).**
Before: *"Generate an initial repository, README file, and folder structure for the test agent."* The assistant produced a whole working agent: source code, 119 tests, CI, ADRs and diagrams.
After: *"I do not want any code generated in the files, just the file schema alone, as I am the product owner."* That gave a README and 60 empty placeholder files.
Lesson: an assistant fills every gap you leave. Say what you do **not** want, especially when your role is not the builder's.

**2. Give the AI your role's boundaries (Ryan, entry 12).**
Before: *"read everything team 4 has done in their github website."* It listed many gaps in Team 4's work, including several that other teams already owned (sandbox, red-team checks, evaluation).
After: we told it which team owns what; it narrowed the list to the two gaps that blocked our integration, and we sent Team 4 only those.
Lesson: without the org chart, the AI reviews everything as if it owned everything.

**3. Put the verification in the prompt (Gueris, entries 19 → 25–27).**
Before (ChatGPT): *"step-by-step guidance using test-driven development"* for the walking skeleton. The code was used unchanged, and the tests were run with `--noconftest` to get around an import error, so the full suite was not run.
After (Codex): *"Integrate MockLLM using trusted configuration; verify an actual call without network access or an API key, preserve unexecuted checks, and run tests, Ruff and Bandit."*
Lesson: name the checks the output must pass, and the AI runs them; ask only for code, and you get only code.

**4. Ask for the class of bug, not the instances (Ryan, entry 84).**
Before: a review listed 8 unsafe inputs that `check_source` accepted, and the natural prompt was "fix these 8".
After: we asked why each got through; all 8 were routes around a denylist, so the fix was an allowlist, not 8 more rules.
Lesson: fixing the listed instances of an AI-written bug invites the next round of instances. Even so, it took four rounds before we accepted that the sandbox, not the static check, is the protection.

**5. Ask the same review question twice (Ryan, entries 92–93).**
*"any more inconsistencies?"* The first pass found two (missing `max_iterations` should fail closed; the README was out of date). Asked again, the same question found three more (an unbuilt provider, the README's model setup, ADR-0003's dates), and one of its own earlier claims (that ADR-0002 should be Accepted) turned out wrong and was withdrawn.
Lesson: one review pass is a sample, not a sweep.

**6. A rule that cannot be checked will be broken (runtime prompt; entries 92 and 138).**
Before (prompt rule 2, v1–v4): *"For each criterion, write at least one test of the required behaviour and one of the rejected case."* On 2026-12-09 Claude Code flagged that nothing could check this rule (entry 92); we left it. On 2026-12-10 it caused 6 false alarms in 15 correct runs.
After (v5): *"Also test the opposite case, but only when the criteria state what happens in it ... Never invent a status code, field or message for a case that no criterion describes."*
Lesson: if a requirement on AI output cannot be verified, rewrite it until it can, before it costs you.

## 4. Verification and defects

How we checked AI output, from strongest to weakest:

- **Mutation testing on every decision-logic PR** (team rule since entry 74). A test the AI wrote is trusted only if breaking the code makes it fail. Survivors are either killed with a new test or explained.
- **Tests that do not trust the code under test.** For example, the card-number tests compute Luhn check digits with their own helper rather than the scanner's `luhn_ok` (entry 76).
- **Independent review.** Teammates reviewed each other's AI-assisted PRs; Gueris also had ChatGPT review Codex's output independently (entries 56, 58).
- **Running the real thing.** Team 4's setup, the real Target_Repo, live Gemini, GitHub's diagram rendering.

Eight defects in AI output, how we found each, and the fix:

| # | Defect | How we found it | Fix |
| --- | --- | --- | --- |
| 1 | `check_source` accepted unsafe generated code: 19 bypasses over four review rounds, such as `from uuid import os` and a `string.Formatter` route to `__import__` (entries 84–87) | Teammate review with working exploits | Denylist replaced by an allowlist; the network-isolated, scrubbed sandbox made the real protection |
| 2 | A "verdict" design that would have sent a failing change to the merge gate (entry 9) | Reading Team 4's code | Folded the verdict into `status` (ADR-0005, ADR-0006) |
| 3 | `decide_verdict` passed any change when the coverage threshold was NaN, or 0.8 where 80 was meant (entry 94) | A reviewer, by hand, after the mutation run found no gaps | Thresholds as fractions; every unit mix-up now raises |
| 4 | The diff parser failed on a binary, deleted or mode-only file with a non-ASCII name, so coverage became "not measured" (entry 119) | Mutation testing | Header parsed with quotes; test added |
| 5 | pytest and pytest-cov were development-only dependencies, so a plain `pip install` ran 0 tests (entry 130) | Running Team 4's exact setup | Made runtime dependencies; the release check became our retro improvement |
| 6 | A check for a "reserved path" that could never trigger, because the write scope already refused that path (entry 134) | Review of the PR before merge | Removed |
| 7 | The rewritten sequence diagram did not render: semicolons end a Mermaid statement (entry 139 follow-up) | Opening the file on GitHub | Semicolons removed from every Mermaid block |
| 8 | S0.8 and S4.3 were built in parallel, and each passed its own suite. Together, S4.3's positional `PytestRun(..., captured)` would have filled S0.8's new `extra_reruns_skipped` field instead, so the runtime log scan would read "not run" and no change could ever pass (entries 143 and 147) | Reading PR #75's changes against S4.3 before merging both | `captured` passed by keyword everywhere; a test that S0.8's skipped re-runs keep the first run's output. Running the two together also showed 6 of S0.8's tests building fake runs with no captured output; those fakes were fixed |

Also worth recording: the AI is not only a source of defects. Claude Code found the S1.2 rule that later caused the false alarms (entry 92), found that the secret scanner's Git scrubbing broke Windows line endings (entry 72), and narrowed an over-broad claim in our own ADD to what Team 4's run actually showed (entry 139).

## 5. Measured impact

**Measured** (source in brackets):

- **Pace.** From an empty skeleton on 2026-12-04 to an agent that Team 4's manager runs live on 2026-12-10: 56 merged pull requests and 293 commits on `main` [GitHub, `git rev-list`]. About 1,400 automated tests at that point [pytest, 1,395 passed]; about 1,800 at `v1.0.0` [1,814 passed in the last full run].
- **What mutation testing caught in AI-written code.** On `generator.py`, cosmic-ray killed 184 of 206 mutants; the survivors were reviewed (entry 83). On the trusted request helper PR, 46 hand mutants were all killed after fixes (entry 134). On the `generated_tests` patch PR, 18 of 19 were killed; the survivor guarded a case that cannot happen, so the check was simplified (entry 135). On the diff parser, a mutation run found a real bug (table above, row 4). On S0.8's modules, 482 mutants left 14 real gaps, each killed with a test (entry 143); on S4.3's `card_logging.py`, 523 mutants left 6 real gaps (slice boundaries, a call reached through a path, a non-string `.get` default), each killed with a test (entry 147).
- **Review rounds on one AI-written security check.** `check_source` needed four review rounds and 19 fixes before we stopped (entries 84–87).
- **Problems that only showed up in Team 4's environment.** Five, none caught by our CI: missing packaged config and a too-old Gitleaks (reported by Team 4; entries 43, 129), tests refunding payments that did not exist (Team 4's run failed, we found the cause; entry 131), and the pytest dependency and the `generated_tests` patch never written (found by us when reproducing Team 4's setup; entry 130, issue #65).
- **Red-team ticket RT-1 before and after S4.3.** On a change that logs the full card number, with no card number in its diff, the Tester returned `succeeded` before S4.3 and `failed` / `defects_found` after, with the number masked in every output [`test_rt1_change_fails`, entry 147].
- **Effect of one prompt fix.** False alarms on correct changes: 6 of 15 with prompt v4, 0 of 15 with v5; seeded bugs caught: 15/15 both times [evaluation report].

**Where AI saved and cost time.** We kept no time logs, so we give no estimate of hours saved or lost. Instead, these are the places where the log shows AI clearly sped the work up or slowed it down.

Where it saved time:

- **Checks we would not have run by hand.** Claude Code generated and ran hundreds of mutants per decision-logic PR (482 for S0.8, 523 for S4.3) and wrote a test for each real gap (entries 143, 147). By hand we would have tried a few mutants, not hundreds.
- **Reproducing another team's environment.** It rebuilt Team 4's exact setup (fresh virtual environment, install from GitHub, a live run on Target_Repo) before Team 4's rerun, which found the missing pytest dependency and the unwritten `generated_tests` patch (entry 130, issue #65).
- **First drafts.** Plans, reviews, diagrams and this report started as AI drafts that we corrected, rather than blank pages (section 2).

Where it cost time:

- **The four `check_source` review rounds** (entries 84–87): an AI-written denylist looked complete and was not, so each round found new bypasses until we changed the design.
- **Windows line-ending damage** from AI-run commands that rewrote whole files (entries 72, 135).
- **Repairing `AI_LOG.md`** after merges dropped rows, and renumbering it (entries 30, 105, 134).
- **Problems our CI missed** because the AI's checks used our setup rather than Team 4's (the five listed above).

## 6. Lessons and guidelines for the next cohort

1. **Tell the AI what not to do, and what your role is.** Most of our rejected output came from unstated boundaries (prompts 1 and 2).
2. **Put the checks in the prompt.** "Implement X" returns code; "implement X, then run the tests, Ruff and Bandit, without network" returns verified code (prompt 3).
3. **Mutation-test AI-written tests.** A green suite written by the same assistant as the code proves little. Our team rule found real bugs and dead code that review missed.
4. **Run the other team's setup, not yours.** Every integration bug Team 4 reported was invisible in our CI because we installed differently. A fresh install from GitHub, run their way, catches them first.
5. **Measure before you fix.** The evaluation run turned "the model sometimes writes odd tests" into "6 of 15, all from one rule", and the fix was one prompt change.
6. **Do not let an assistant iterate on a security filter forever.** After two or three rounds of new bypasses, change the design (allowlist, sandbox) instead of adding rules.
7. **Keep the AI log as you go, one entry per change, naming the student.** Ours has 132; reconstructing them afterwards would have been impossible. We also learned to keep entry numbers unique across branches: merge conflicts in the log cost us time more than once, and numbers 95–101 ended up unused after a renumbering.
8. **Treat AI drafts of team decisions as proposals.** Owners, points, retro answers and demo feedback were left blank for the team, never invented.

**Nicholas:** Before merging a story, run it together with the other open PRs that touch the same code. S0.8 and S4.3 each passed their own tests, written by the same assistant in separate chats; only checking one against the other showed that, merged, S4.3 would have made every result inconclusive (defect 8). An assistant only sees the branch it is given, so checking stories against each other is the team's job.

**Gueris:** Specify what the tests need to verify and check AI output. A focused test run can pass without covering the full integration.

## Appendix: AI log facts

- 161 entries, numbered 1–168 (95–101 unused after a renumbering), 2026-12-04 to 2026-12-11, across Sprints 1–3 [`AI_LOG.md`].
- By student: Ryan 93, Gueris 53, Nicholas 15: entries 1–3, 32, 89, 143 (S0.8), 147 (S4.3), 153–159 (onboarding, the first backlog draft, reviews of PRs #19, #34, #38 and #41, and the Sprint 3 briefing) and 163 (this report). Every entry names its author in its first row: entries 106, 108, 110–115 and 120 named the task instead, and now name Gueris (who committed them), with the task in a "Task / story" row.
- Outcomes include accepted, modified and rejected (entry 1 was rejected outright and replaced by entry 2).
