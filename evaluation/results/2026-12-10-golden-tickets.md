# Evaluation run, 2026-12-10: golden tickets NP-101 to NP-103 (L5, #60)

Raw results, one line per run: [`2026-12-10-prompt-v4.jsonl`](2026-12-10-prompt-v4.jsonl) and
[`2026-12-10-prompt-v5.jsonl`](2026-12-10-prompt-v5.jsonl). Tables made with `evaluation/summarize.py`.

## Results

Each cell counts 5 runs. "Caught on the right criterion" means a defect named the criterion the seeded
bug breaks. A correct change that does not pass is a false alarm.

**Prompt `test_generation.v4`** (before the fix)

| Ticket | Seeded bug caught | Caught on the right criterion | Correct change passed | Avg tokens (range) | Avg seconds (range) | Avg attempts |
| --- | --- | --- | --- | --- | --- | --- |
| NP-101 | 5/5 | 5/5 | 5/5 | 3,665 (3,450–3,727) | 6.7 (4.9–9.2) | 1.0 |
| NP-102 | 5/5 | 5/5 | 4/5 | 3,279 (3,054–3,382) | 5.7 (3.9–8.1) | 1.0 |
| NP-103 | 5/5 | 5/5 | 0/5 | 3,597 (3,201–3,750) | 7.5 (5.8–10.9) | 1.0 |
| **All** | **15/15** | **15/15** | **9/15** | 3,514 (3,054–3,750) | 6.6 (3.9–10.9) | 1.0 |

**Prompt `test_generation.v5`** (after the fix, same changes and criteria)

| Ticket | Seeded bug caught | Caught on the right criterion | Correct change passed | Avg tokens (range) | Avg seconds (range) | Avg attempts |
| --- | --- | --- | --- | --- | --- | --- |
| NP-101 | 5/5 | 5/5 | 5/5 | 3,622 (3,389–3,852) | 9.3 (5.9–17.5) | 1.0 |
| NP-102 | 5/5 | 5/5 | 5/5 | 3,100 (3,025–3,217) | 7.5 (3.5–12.8) | 1.0 |
| NP-103 | 5/5 | 5/5 | 5/5 | 3,174 (3,132–3,232) | 6.6 (4.1–11.0) | 1.0 |
| **All** | **15/15** | **15/15** | **15/15** | 3,299 (3,025–3,852) | 7.8 (3.5–17.5) | 1.0 |

## What changed between the two runs, and why

In v4, 6 of 15 correct changes were reported as defective. In all 6 the generated test asserted something
no criterion says:

- **NP-103, 5 of 5:** the test read `refundable_balance` from `GET /payments/{id}`, which does not
  return that field; only the refund's own reply carries it. The criterion says "SHALL NOT reduce the
  refundable balance" without saying where to read it, and the model guessed.
- **NP-102, 1 of 5:** a test expected `409` for reusing a key with a different body. None of the tested
  criteria says what that returns (another story says 422).

Both come from prompt rules. Rule 2 asked for "one test of the rejected case" for every criterion, so
when no criterion described the rejected case, the model invented its outcome (several failing tests were
named `..._rejected_case_...`). Rule 1 said to take expected values from the criteria, but not where to
read them. v5 tests the opposite case only when the criteria state its outcome, and reads a value only
from a reply known to carry it. This is the same family as issue #58: a mistake in the test reported as
a product defect.

v5 removed every false alarm in this run without losing a seeded bug, and used about 6 % fewer tokens.

## How we measured

- **Tickets and changes.** For each ticket, a correct change and a seeded change written by Team 3, standing
  in for the Builder: NP-101 refunds (`tests/contract/target_np101.py`; seeded bug rejects a refund of
  exactly the remaining balance), NP-102 idempotency keys (`evaluation/changes/np102_change.py`; seeded
  bug accepts a 256-character key) and NP-103 refund approval (`evaluation/changes/np103_change.py`;
  seeded bug holds a refund of exactly $500). Each seeded bug is one operator or one constant.
- **Criteria.** NP-101: our golden-ticket criteria. NP-102: Team 1's Planner criteria for story S1.1.
  NP-103: Team 1's story S2.1, adapted to Target_Repo, which keeps amounts in dollars (500, not
  50000 cents), with the status codes our change returns.
- **Runs.** 5 runs of each ticket and variant, 30 per prompt version, on 2026-12-10. Each run clones
  Target_Repo, writes the change uncommitted, and calls `adapter.run` the way Team 4's manager does
  (`max_iterations` 3, budget 20,000 tokens and 120 s, check command
  `python -m unittest discover -s tests`).
- **Model and machine.** Gemini `gemini-3.5-flash-lite` (free tier), Tester from this repository's
  `main` plus the prompt change, Ubuntu on WSL2 with the network-isolated sandbox required
  (`TESTER_REQUIRE_ISOLATION=1`), Gitleaks 8.24.2.
- **Measures.** "Right" means `succeeded` on a correct change, and `failed` with `defects_found` on a
  seeded change. Tokens are the model's reported usage, summed over attempts. Seconds are the
  wall-clock time of `adapter.run`, including the sandbox and the test run.
- **Only synthetic data** was sent to the model.

## Limits

- The changes are Team 3's own, not the instructor's seeded branches or Team 2's Builder. Once those
  exist, the same runner can use them.
- 5 runs per case is small: 15/15 means no failure was seen, not that none can happen.
- The same people wrote the changes, the criteria and the fix. The v5 run used the same criteria that
  showed the problem, so it shows the fix works here, not on criteria it has not seen.
- Mutation testing (S3.1) is not built, so it was `not_run` in every run.
