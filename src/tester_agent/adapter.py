"""Team 4's entry point for the Tester (story S0.6, contract section 1).

Register it in Govern-Repo's orchestrator.py with one line:

    from tester_agent.adapter import run as tester_run
    AGENTS = {..., "tester": tester_run}

Team 4 calls ``run(task, repo_path, config)`` and checks the returned dict with its own
``validate_result``. ``config`` is Team 4's trusted ``make_config()``:
``{approval, base_commit, artifacts_dir, check_commands, approved_dependencies}``.
``check_commands`` and ``approved_dependencies`` are used by later stories (S2.2, S0.7).
"""

from __future__ import annotations

import os
from pathlib import Path
from time import perf_counter
from typing import Any

from pydantic import ValidationError

from .config import TesterConfig, load_config
from .contract import EnvelopeRejected, parse_task, validate_result
from .pipeline import TesterAgent


def run(task: dict, repo_path: str, config: dict | None) -> dict:
    """Run the Tester on Team 4's prepared workspace and return a result envelope dict."""
    started = perf_counter()
    config = config or {}
    try:
        parsed = parse_task(task)
    except EnvelopeRejected as e:
        if not (e.run_id and e.task_id):
            raise  # nothing to address a result to; Team 4 records agent_error
        return _failed(e.run_id, e.task_id, started, e.code, e.message)

    artifacts_dir = config.get("artifacts_dir")
    if artifacts_dir is not None:
        problem = artifacts_dir_problem(artifacts_dir, repo_path)
        if problem:
            return _failed(parsed.run_id, parsed.task_id, started, "artifacts_dir_invalid", problem)

    cfg = _base_config()
    cfg.repository.path = Path(repo_path)
    try:
        cfg.repository.base_commit = config.get("base_commit")
    except ValidationError:
        return _failed(parsed.run_id, parsed.task_id, started, "invalid_base_commit",
                       "Trusted base_commit must be a full 40-character lowercase commit ID.")
    if artifacts_dir:
        cfg.artifacts.root = Path(artifacts_dir)
    # Without artifacts_dir the Tester returns no artifacts (ADR-0007); its step log then
    # goes to its own configured artifacts folder, never into the throwaway workspace.

    approval = config.get("approval")
    agent = TesterAgent(cfg, approvals=[approval] if approval else [],
                        approved_dependencies=config.get("approved_dependencies") or [],
                        reports=bool(artifacts_dir))
    return agent.run(parsed).to_dict()


def artifacts_dir_problem(artifacts_dir: Any, repo_path: str) -> str | None:
    """Contract section 4: absolute, and never inside the workspace Team 4 deletes."""
    if not isinstance(artifacts_dir, str) or not artifacts_dir.strip():
        return "artifacts_dir must be a non-empty string"
    if not os.path.isabs(artifacts_dir):
        return "artifacts_dir must be an absolute path"
    folder, repo = os.path.realpath(artifacts_dir), os.path.realpath(repo_path)
    if folder == repo or folder.startswith(repo + os.sep):
        return "artifacts_dir must not be inside the repo workspace"
    return None


def _base_config() -> TesterConfig:
    """The Tester's own settings (model provider, check settings). Team 4 overrides the rest.
    Installed with pip, this is the copy shipped in the package (config.default_config_path)."""
    return load_config()


def _failed(run_id: str, task_id: str, started: float, code: str, message: str) -> dict:
    return validate_result({
        "contract_version": "0.1",
        "run_id": run_id,
        "task_id": task_id,
        "agent": "tester",
        "status": "failed",
        "outputs": {"tests_run": 0, "defects": [],
                    "summary": f"Stopped before running anything: {message}"},
        "artifacts": [],
        "metrics": {"iterations": 0, "tokens": 0, "seconds": perf_counter() - started},
        "errors": [{"code": code, "message": message}],
    }).to_dict()
