AI usage log.

Template:

| Field                            | Your entry (example from a Track A student)|
|------------                      |-----|
| Entry # / date                   |   4 / Oct 21, 7:40 pm  |
| Tool, model, mode                | GitHub Copilot, agent mode (auto model)|
| Slice                            | Slice 3: domain rule validate_schedule()|
| Development stage                | Building the agent |
| Prompt (verbatim or summarized)  | Pasted the contract and three boundary examples (44, 45, 46 minutes) from requirements.md. Asked for the function and tests only, no new dependencies, only files in /src/orders.  |
| What the AI produced     | The function and four tests. It called datetime.now() directly and also added a helper module I did not request. |
| What I verified | Ran pytest (all passed, but tests used the real clock). Read the full diff. Mutation check: changed 45 to 44 in the rule and a test failed, as expected. |
| What I changed and why | Injected a clock parameter so tests are deterministic. Deleted the unrequested helper module (scope creep).|
| Outcome | Modified, then accepted. Committed as “Add 45-minute lead-time rule (AI-assisted, clock injected)”.|

*** Start of Entries ***

| Field | Nicholas Taormina |
|---|---|
| Entry # / date | 1 / Dec 4, 2026, 4:45 pm |
| Tool, model, mode | Claude (Opus 5.5), chat assistant with code workspace |
| Slice | E0.6 – Initialize Team Repository |
| Development stage | Project initialization and architecture |
| Prompt (verbatim or summarized) | Attached the capstone assignment PDF and the Builder Agent Interface Contract V0.1. "NorthPay Payments is a mid-sized fictional payments management system. Generate an initial repository, README file, and folder structure for the test agent. Follow the Test Agent's mission, inputs, outputs, and core capabilities specified in the capstone assignment." |
| What the AI produced | A full working Tester Agent scaffold: draft Tester Contract V0.1, JSON schemas and samples, Python source (test generation, pytest/coverage runner, flaky triage, mutation testing, Bandit and secret scanning, guardrails), a synthetic demo sandbox with a seeded defect, 119 tests, CI pipeline, README, plan, backlog, ADRs, and diagrams. |
| What I verified | Reviewed the delivered zip and README against the Tester Agent charter in the assignment. |
| What I changed and why | Did not use it. As Product Owner I only wanted the folder and file structure, not generated code. |
| Outcome | Rejected. Replaced by entry 2. |

---


| Field | Nicholas Taormina |
|---|---|
| Entry # / date | 2 / Dec 4, 2026, 5:05 pm |
| Tool, model, mode | Claude (Opus 5.5), chat assistant with code workspace |
| Slice | E0.6 – Initialize Team Repository |
| Development stage | Project initialization and architecture |
| Prompt (verbatim or summarized) | "I do not want any code generated in the files, just the file schema alone, as I am the product owner." |
| What the AI produced | A repository skeleton: a README with the Tester Agent's mission, inputs, outputs, done criteria, epics E1–E4, an annotated folder tree, ground rules, and a team-roles table, plus 60 empty placeholder files and folders (contracts, config, src modules per epic, tests, evaluation, docs). |
| What I verified | Checked that every file except the README is empty and that the folder structure matches the Tester Agent's capabilities in the assignment. |
| What I changed and why | Nothing. |
| Outcome | Accepted. Committed and pushed to the Test-Repo GitHub repository. |

---


| Field | Nicholas Taormina |
|---|---|
| Entry # / date | 3 / Dec 4, 2026, 6:11 pm |
| Tool, model, mode | Claude (Opus 5.5), chat assistant with code workspace |
| Slice | AI usage log |
| Development stage | Documentation |
| Prompt (verbatim or summarized) | Attached the team's existing AI usage log. "Structure my AI_LOG just like this one. Also how do I paste the tables into GitHub." |
| What the AI produced | This AI_LOG.md in the team's table format, with entries 1–3 for my work so far, and instructions for adding Markdown tables on GitHub. |
| What I verified | Previewed the file on GitHub to confirm the tables render. |
| What I changed and why | |
| Outcome | |
