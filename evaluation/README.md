# Evaluation

- `run_golden.py`: runs NP-101 to NP-103, each with a correct and a seeded change, N times on a live model, the way Team 4's manager calls the Tester. Usage is in the file's docstring.
- `summarize.py`: turns a results file into the table used in the reports.
- `changes/`: Team 3's synthetic NP-102 and NP-103 changes (correct and seeded), standing in for the Builder. NP-101's is `tests/contract/target_np101.py`.
- `results/`: raw results and reports, including the [L5 Sprint 3 baseline and comparison method](results/2026-12-10-golden-tickets.md#l5-sprint-3-baseline).
- `record_gemini.py` and `recordings/`: the recorded Gemini reply for NP-101, replayed in tests and CI.
- `golden/`: the golden-ticket task envelopes.
