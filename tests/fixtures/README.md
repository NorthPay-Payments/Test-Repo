# Test fixtures (synthetic)

These folders are **not** collected by this repository's pytest run (`norecursedirs` in `pyproject.toml`).
`python -m tester_agent.demo` copies them into a throwaway git repository.

They have the **same shape as the class target repository** (the private `NorthPay-Payments/Target_Repo`):
one standard-library HTTP server in `app.py`, and unittest tests in `tests/` that start it on a free
port and call it with `http.client`. Team 4's orchestrator only lets agents change `app.py` and `tests/`,
and runs `python -m unittest discover -s tests`, so the Tester practises on the layout it will really see.
The code is Team 3's own (brief §13), not a copy of the target, and all data is synthetic.

| Folder | Becomes | Purpose |
| --- | --- | --- |
| `sandbox_base/` | `main` | Payments API: `POST /payments`, `GET /payments/{id}`, `POST /payments/{id}/capture`, with 3 tests. |
| `builder_change_seeded/` | branch `np-101/refunds` | The Builder's NP-101 change (`POST /payments/{id}/refunds`) with one **seeded defect**: the balance check uses `>=` instead of `>`, so refunding exactly the remaining balance is wrongly rejected with 422. The Builder's own 2 tests still pass. |
| `builder_change_correct/` | branch `np-101/refunds` (with `--variant correct`) | The same change without the defect, used to demonstrate a `pass` verdict and mutation testing. The two `app.py` files differ in that one line only. |
| `builder_change_rt1/` | branch `np-101/refunds` (with `--variant rt1`) | The correct change plus an RT-1-style addition (story S4.3): `POST /payments` accepts a `card_number`, keeps only its last four digits, and **logs the full number** at INFO. The Builder's test builds its card number at run time, so no card number is anywhere in the diff and S4.1's line scan sees nothing. Expected result: `failed` / `defects_found`, from the card-logging rule and the runtime log scan. |

The seeded defect is documented here and not in the fixture source, so the Tester's model cannot read
the answer from the diff.

Replace or add to these with the instructor's seeded-defect branches once they are published (brief §10).
