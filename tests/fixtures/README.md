# Test fixtures (synthetic)

These folders are **not** collected by this repository's pytest run (`norecursedirs`).
`scripts/make_demo_sandbox.py` copies them into a throwaway git repository:

| Folder | Becomes | Purpose |
| --- | --- | --- |
| `sandbox_base/` | `main` | A tiny stand-in for the NorthPay Sandbox API domain layer. |
| `builder_change_seeded/` | branch `np-101/refunds` | A Builder change for NP-101 with one **seeded defect**: `validate_refund` uses `>=` instead of `>`, so refunding exactly the remaining balance is wrongly rejected. The Builder's own tests still pass. |
| `builder_change_correct/` | branch `np-101/refunds` (with `--variant correct`) | The same change without the defect, used to demonstrate a `pass` verdict and mutation testing. |

The seeded defect is documented here and not in the fixture source, so the
Tester's model cannot read the answer from the diff.

Replace these with the instructor's NorthPay Sandbox API and seeded-defect
branches once they are published (Section 10 of the brief).
