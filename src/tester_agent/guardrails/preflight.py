"""Checks that run before the Tester does any work.

S0.6: the recorded human plan approval. S2.1 adds the branch and commit checks here.

Approval records use Team 4's shape (contract section 4):
``{gate, run_id, approved, approved_by, approved_at, why}``. Team 4 passes one record in
its trusted config; a standalone run reads a list of them from ``approvals.file``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PLAN_GATE = "PLAN_APPROVAL"


def plan_approval_problem(records: list[Any], run_id: str) -> str | None:
    """Return None if a human approved the plan for this run, otherwise the reason.

    Fail closed: only a PLAN_APPROVAL record for this exact run_id with ``approved``
    set to the boolean True counts. A merge approval, another run's approval, or a
    truthy string such as "yes" does not.
    """
    for record in records:
        if (
            isinstance(record, dict)
            and record.get("gate") == PLAN_GATE
            and record.get("run_id") == run_id
            and record.get("approved") is True
        ):
            return None
    return f"No recorded human plan approval for run {run_id}."


def load_approval_records(path: Path) -> list[Any]:
    """Read the approvals file for a standalone run. Missing or unreadable means no approval."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []
