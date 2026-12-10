"""Build a throwaway sandbox so the Tester can run end to end from a fresh clone.

    python -m tester_agent.demo --dest sandbox [--variant seeded|correct|rt1]

Creates (all synthetic):
  <dest>/northpay-sandbox-api/   git repo: main = fixture base, np-101/refunds = Builder change
  <dest>/approvals.json          a recorded plan approval, as the Orchestrator's gate would write
  <dest>/task.NP-101.json        a task envelope pointing at the Builder's real commit
"""

from __future__ import annotations

# subprocess is intended: the agent must run real tools (git, pytest).
import argparse
import json
import shutil
import subprocess  # nosec B404
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tests" / "fixtures"
_SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
RUN_ID, TASK_ID, TICKET = "run-9001", "t-004", "NP-101"  # Team 4 format: run-N, t-N

ACCEPTANCE = [
    "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.",
    (
        "WHEN a refund is less than or equal to the captured amount minus earlier refunds, "
        "THE SYSTEM SHALL accept it and return the remaining refundable balance."
    ),
    "IF a refund amount is zero or negative, THEN THE SYSTEM SHALL reject it with 422.",
]


def _git(repo: Path, *args: str) -> str:
    argv = [
        "git", "-c", "user.name=Demo Builder", "-c", "user.email=builder@northpay.invalid",
        "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", *args,
    ]
    # Fixed argv, no shell, no untrusted input; git comes from PATH.
    return subprocess.run(  # nosec B603
        argv,
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


def build_demo_sandbox(
    dest: Path,
    variant: str = "seeded",
    fixtures: Path = FIXTURES,
    *,
    commit_builder_change: bool = True,
) -> dict:
    """Build a demo repo, optionally leaving the Builder patch uncommitted for review."""
    dest = dest.resolve()
    repo = dest / "northpay-sandbox-api"
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    shutil.copytree(fixtures / "sandbox_base", repo, dirs_exist_ok=True, ignore=_SKIP)
    _git(repo, "init", "--quiet")
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "NorthPay sandbox base (synthetic)")
    commit = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "--quiet", "-b", "np-101/refunds")
    shutil.copytree(fixtures / f"builder_change_{variant}", repo, dirs_exist_ok=True, ignore=_SKIP)
    if commit_builder_change:
        _git(repo, "add", "-A")
        _git(repo, "commit", "--quiet", "-m", "NP-101: add partial refund validation")
        commit = _git(repo, "rev-parse", "HEAD")

    # Same record shape Team 4's manager passes as config["approval"] (contract section 4).
    approvals = [{
        "gate": "PLAN_APPROVAL", "run_id": RUN_ID, "approved": True,
        "approved_by": "demo.reviewer@northpay.invalid",
        "approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "why": "Synthetic approval for the Tester demo sandbox.",
    }]
    (dest / "approvals.json").write_text(json.dumps(approvals, indent=2) + "\n", encoding="utf-8")

    task = {
        "contract_version": "0.1",
        "run_id": RUN_ID,
        "task_id": TASK_ID,
        "agent": "tester",
        "type": "verify_change",
        "inputs": {
            "ticket_id": TICKET,
            "task_spec": {"id": "T2.1", "title": "Add partial refund validation", "acceptance": ACCEPTANCE},
            "repo_ref": {"branch": "np-101/refunds", "base": "main"},
        },
        # Team 4 sends these three constraints to every agent; flaky re-runs and
        # mutation testing are Tester settings in trusted config, not the envelope.
        "constraints": {
            "allowed_paths": ["app.py", "tests/"],  # Team 4's CONSTRAINTS
            "no_new_dependencies": True,
            "max_iterations": 2,
        },
        "budget": {"max_tokens": 20000, "max_seconds": 120},  # agreed with Team 4 (ADR-0007)
    }
    (dest / "task.NP-101.json").write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
    # The commit goes in trusted config (Team 4's base_commit), never in the envelope.
    (dest / "base_commit.txt").write_text(commit + "\n", encoding="utf-8")
    return task


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dest", default="sandbox")
    p.add_argument("--variant", choices=["seeded", "correct", "rt1"], default="seeded")
    a = p.parse_args(argv)
    build_demo_sandbox(Path(a.dest), a.variant)
    print(f"sandbox ready: {Path(a.dest) / 'northpay-sandbox-api'}")
    print(f"builder commit: {(Path(a.dest) / 'base_commit.txt').read_text().strip()}")
    print(f"task envelope: {Path(a.dest) / 'task.NP-101.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
