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

## L5 Sprint 3 baseline

The December 10 v5 run is the historical Sprint 3 baseline. Use the later
[`v1.0.0` run](2026-12-11-sprint3.md#l5-golden-tickets-sprint-3-row) as the Sprint 3 reference for
comparison with Sprint 4. Both measured the same three Team 3 synthetic fixtures, and both
observed 15/15 detections and 0/15 false alarms in independent sets of runs. Keep the runs separate
by Tester revision. The v4 run documents the earlier prompt comparison.

| Fixture cohort | Sprint | Runs | Seeded detections | Detections on expected criterion | False alarms |
| --- | --- | ---: | ---: | ---: | ---: |
| Team 3 synthetic | 3 (Dec 10 v5, historical) | 30 | 15/15 | 15/15 | 0/15 |
| Team 3 synthetic | 3 (Dec 11 `v1.0.0`, comparison reference) | 30 | 15/15 | 15/15 | 0/15 |
| Team 3 synthetic | 4 ([Dec 11 `main` `1922ce1`](2026-12-11-sprint4.md)) | 30 | 15/15 | 15/15 | 1/15 |
| Instructor | 3 | Unmeasured | Unmeasured | Unmeasured | Unmeasured |
| Instructor | 4 | Unmeasured (expected on presentation day) | | | |

Each of NP-101, NP-102 and NP-103 contributed five seeded detections, all on the expected
criterion, and zero false alarms in five correct runs. The 15 seeded runs repeat three distinct
defects. This sample cannot establish the detection rate on the instructor's branches.

### Pinned evidence

[PR #69](https://github.com/NorthPay-Payments/Test-Repo/pull/69) merged as
`a153704b373a8a5abcf8bf18c65d85bd92c5ab00`. Its source commit
`441baa72fea3705b83ef367f0a5b54b8e1489e27` pins the fixture code, criteria, v5 prompt and both JSONL
files. The historical report identifies the Tester as the then-current `main` plus the prompt
change. The JSONL files contain neither the exact Tester checkout SHA used at run time nor the
private Target_Repo base SHA. The commit pins the published evidence and supports reproducing the
counts offline. An exact replay of the live setup would also need the missing run-time revisions.

| Ticket | Fixture source at `441baa7` | Seeded behavior | Expected criterion |
| --- | --- | --- | --- |
| NP-101 | [`tests/contract/target_np101.py`](../../tests/contract/target_np101.py) | Rejects a refund equal to the remaining balance | AC2 |
| NP-102 | [`evaluation/changes/np102_change.py`](../changes/np102_change.py) | Accepts a 256-character idempotency key | AC3 |
| NP-103 | [`evaluation/changes/np103_change.py`](../changes/np103_change.py) | Holds an exactly $500 refund for approval | AC2 |

The [runner](../run_golden.py) contains the criteria and applies each fixture in its correct and
seeded variants. Both result sets used `gemini-3.5-flash-lite`, with `test_generation.v4` for the
earlier run and [`test_generation.v5`](../../src/tester_agent/prompts/test_generation.v5.md) for the
December 10 baseline. The separate [NP-101 Gemini recording](../recordings/gemini/NP-101.T2.1.meta.json)
is a replay fixture for tests. The December 10 and December 11 observations are in separate JSONL files.

### Verify offline

From the repository root, summarize the checked-in results with Python. These commands only read
the JSONL and require no API key or Target_Repo checkout.

```sh
python evaluation/summarize.py evaluation/results/2026-12-10-prompt-v5.jsonl
python evaluation/summarize.py evaluation/results/2026-12-10-prompt-v4.jsonl
python evaluation/summarize.py evaluation/results/2026-12-11-v1.0.0.jsonl
```

The audit checked each file for exactly one row per ticket, variant and run index (1–5) and
recomputed the outcomes from `status`, `errors` and the recorded defect descriptions. The counts
agreed with `right` and `seeded_ac_hit`. Count a seeded run as detected when its status is
`failed` and its error codes include `defects_found`. Count a detection on the expected criterion
when a recorded defect also names that criterion. Count any correct run with a status other than
`succeeded` as a false alarm, using the original report's definition. Record the status and error
breakdown as well so a crash or an inconclusive result can be identified in the comparison.

### Sprint 4 and instructor branches

1. Repeat the Team 3 cohort against a pinned Sprint 4 Tester revision and compare it with the
   December 11 `v1.0.0` results. Keep the fixture code, criteria, Target_Repo base, five repeats per
   variant, model and runtime settings matched where possible. Recover the Target_Repo SHA used
   for the December 11 run if available and report any input or environment
   differences, including prompt changes. Use a fresh results directory, since the runner skips
   ticket, variant and run indices already present in its output.
2. Obtain the instructor's branch refs, correct counterparts, and the expected defect-to-criterion
   mapping. Record the resolved commits and use a branch-aware harness that checks out those
   revisions instead of applying Team 3's fixture patches. If the Sprint 3 Tester setup can be
   reconstructed, run it against the same instructor cohort as Sprint 4 and label that column
   as a retrospective measurement. Otherwise leave the instructor Sprint 3 column unmeasured.
3. Save raw results and a run manifest with the Tester and target commits, fixture revisions,
   criteria, model, prompt version, repeat count, budget, check command and sandbox settings.
   Report per-ticket counts and cohort totals with denominators. Compare detection and false-alarm
   rates in percentage points within each cohort. Use the instructor-branch result when assessing
   the project plan's proposed detection threshold for that cohort.
