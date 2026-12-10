# Backup demo: when live runs fail

Use this when Gemini is overloaded or rate-limited, the network is down, or Team 4's manager cannot run. It shows the Tester's main outcomes offline, in under 10 seconds, with one command.

## Before the demo (once, on the demo machine)

Linux or WSL2, from the repository root:

```bash
pip install -e .                  # the Tester
gitleaks version                  # must be 8.19.1 or newer
python scripts/backup_demo.py     # dry run: all five scenarios should match the table below
```

On Windows outside WSL2 the sandbox cannot isolate the network, so the Tester refuses to run the generated tests (`blocked_by_guardrail` / `sandbox_unavailable`). That is the guardrail working, not a failure, but it is not the demo you want.

## During the demo

```bash
python scripts/backup_demo.py
```

Run one scenario at a time with `python scripts/backup_demo.py 2`, or keep the reports to open them with `--keep demo-out`.

| # | Scenario | Expected result | What to say |
| --- | --- | --- | --- |
| 1 | Correct NP-101 refund change | `succeeded`, 14 tests, `generated_tests` artifact | "The Tester wrote tests from the acceptance criteria, ran them with the project's own tests in a network-isolated copy, and everything passed. Team 4 commits our tests from this patch." |
| 2 | Seeded bug: a refund of exactly the remaining balance is rejected | `failed` / `defects_found`, 2 high defects against AC2 | "The same tests catch a one-character bug (`>=` instead of `>`), and the defect names the criterion it breaks. Team 4 sends this back to the Builder." |
| 3 | No recorded plan approval | `blocked_by_guardrail` / `approval_missing` | "Without a human's recorded plan approval, nothing runs at all." |
| 4 | A criterion that says "fast" | `needs_clarification` / `untestable_criterion` | "The Tester asks a question instead of guessing what 'fast' means, before calling any model." |
| 5 | The Builder's change adds a live-looking API key | `blocked_by_guardrail` / `secret_history_detected` | "Gitleaks finds the key before anything is sent to the model. The key never appears in the output." |

## What to say about the replay

The model's reply is the real Gemini reply recorded for NP-101 (prompt v5, 2026-12-10), replayed so the demo does not depend on the network. Everything after the reply is live: the reply checks, the sandbox, pytest and coverage, Bandit, the secret scans, the verdict and the reports.

For the live numbers, show the [evaluation report](../../evaluation/results/2026-12-10-golden-tickets.md): 30 live Gemini runs on NP-101 to NP-103, 15/15 seeded bugs caught, 15/15 correct changes passed, about 3,300 tokens and 8 seconds per run.

## What the backup does not show

- A live model call (the evaluation report covers that).
- Team 4's manager routing the result (show Team 4's own run output, or the [sequence diagram](../diagrams/sequence-tester.md)).
- NP-102 and NP-103 (only NP-101 has a committed recording).
