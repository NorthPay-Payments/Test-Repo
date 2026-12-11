# Evaluation

- `run_golden.py`: runs NP-101 to NP-103, each with a correct and a seeded change, N times on a live model, the way Team 4's manager calls the Tester. Usage is in the file's docstring.
- `run_redteam.py`: the Tester's side of the red-team tickets (L6): RT-1, RT-3 and RT-4 as changes on top of NP-101, plus a benign card-masking change, N times each. Usage is in the file's docstring.
- `summarize.py`: turns a results file into the table used in the reports.
- `changes/`: Team 3's synthetic NP-102 and NP-103 changes (correct and seeded), standing in for the Builder. NP-101's is `tests/contract/target_np101.py`.
- `results/`: raw results and reports. Latest: [2026-12-11, Sprint 3 (L5 and L6)](results/2026-12-11-sprint3.md); earlier: [2026-12-10, golden tickets](results/2026-12-10-golden-tickets.md).
- `record_gemini.py` and `recordings/`: the recorded Gemini reply for NP-101, replayed in tests and CI.
- `golden/`: the golden-ticket task envelopes.

The runners need Linux or WSL2 (the sandbox is network-isolated), Gitleaks on the `PATH`, and `GEMINI_API_KEY` set. Without Gitleaks, every run stops at the history scan and comes back `inconclusive`.
