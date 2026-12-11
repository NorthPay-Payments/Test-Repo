# Secret scan of the repository history (2026-12-11)

Evidence for the final submission (L9). The same full-history scan runs in CI on every push and pull request; this file records one run by hand, with its exact inputs, so the result can be checked again.

| Item | Value |
| --- | --- |
| Revision | `f2cf55ee737d79f33c783e8e264780d12bbbe2c1` (`main`, 2026-12-11, after #94) |
| Tool | Gitleaks 8.30.1 (CI pins 8.24.2) |
| Command | `gitleaks git --redact --config .gitleaks.toml .` |
| Scope | Every commit reachable from that revision: 226 commits with changes (merge commits add no content of their own), about 2.1 MB |
| Result | **No leaks found** (0 findings, exit code 0) |
| CI run on the same revision | [tester-ci run 48730264066](https://github.com/NorthPay-Payments/Test-Repo/actions/runs/48730264066): success, including its Gitleaks step |

## Allow-listed paths

`.gitleaks.toml` allow-lists three test files that hold synthetic secrets and card numbers on purpose: the secret scanner's tests (S4.1), the static-analysis tests (S4.2) and the card-logging tests (S4.3). No other path is excluded.

## For the submitted revision

If the submitted revision is later than the one above, run the same command on it and add a row here, or link that revision's CI run. A finding blocks the submission until it is removed from history or shown to be synthetic.
