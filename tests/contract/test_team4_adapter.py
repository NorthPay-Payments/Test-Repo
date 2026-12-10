"""S0.6: Team 4's entry point, tester_agent.adapter.run(task, repo_path, config).

The config dicts below mirror Team 4's make_config() in Govern-Repo orchestrator.py
(commit 0f4ac3c). Every result is checked with Team 4's own validate_result.
"""

from __future__ import annotations

import json

import pytest

from tester_agent import adapter, pipeline
from tester_agent.adapter import run as team4_run
from tester_agent.contract import validate_result

from . import team4_contract as team4


@pytest.fixture(autouse=True)
def _tester_settings(seeded_env, monkeypatch):
    """Use the sandbox's Tester settings, so nothing is written into this repo's artifacts/."""
    monkeypatch.setattr(adapter, "_base_config", lambda: seeded_env.cfg.model_copy(deep=True))


def _team4_config(env, approved=True, run_id=None, artifacts_dir=None, gate="PLAN_APPROVAL"):
    """The trusted config Team 4's make_config() passes as the third argument."""
    approval = {"gate": gate, "run_id": run_id or env.task["run_id"], "approved": approved,
                "approved_by": "reviewer@northpay.test", "approved_at": "2026-12-04T18:00:00+00:00",
                "why": "Plan covers refund limits."}
    config = {"approval": approval, "check_commands": ["python -m unittest discover -s tests"],
              "approved_dependencies": ["pydantic", "requests"], "base_commit": env.head()}
    if artifacts_dir is not None:
        config["artifacts_dir"] = str(artifacts_dir)
    return config


def _call(env, config):
    result = team4_run(env.task, str(env.repo), config)
    assert isinstance(result, dict)
    assert team4.validate_result(result, env.task)  # Team 4's own check
    validate_result(result, artifacts_required=False)  # ours, stricter
    return result


def test_team4_entry_point_returns_contract_dict(seeded_env, tmp_path):
    """Team 4 calls tester.run(task, repo_path, config) and checks the dict with validate_result."""
    result = _call(seeded_env, _team4_config(seeded_env, artifacts_dir=tmp_path / "reports"))
    assert (result["run_id"], result["task_id"]) == (seeded_env.task["run_id"], seeded_env.task["task_id"])
    assert set(result["outputs"]) == {"tests_run", "defects", "summary"}
    assert set(result["metrics"]) == {"iterations", "tokens", "seconds"}
    assert result["status"] != "succeeded"  # walking skeleton: no check has run yet
    assert seeded_env.tracked_changes() == ""  # the Tester never changes tracked files


def test_team4_entry_point_without_approval_blocks(seeded_env):
    result = _call(seeded_env, {**_team4_config(seeded_env), "approval": None})
    assert result["status"] == "blocked_by_guardrail"
    assert result["errors"][0]["code"] == "approval_missing"


@pytest.mark.parametrize("change", [
    {"approved": False},
    {"approved": "yes"},  # only the boolean True counts
    {"run_id": "run-1"},  # another run's approval
    {"gate": "MERGE_APPROVAL"},  # the wrong gate
])
def test_team4_approval_must_match_this_run_and_gate(seeded_env, change):
    config = _team4_config(seeded_env)
    config["approval"].update(change)
    result = _call(seeded_env, config)
    assert result["status"] == "blocked_by_guardrail"
    assert result["errors"][0]["code"] == "approval_missing"


def test_step_log_goes_to_artifacts_dir(seeded_env, tmp_path):
    reports = tmp_path / "reports"
    _call(seeded_env, _team4_config(seeded_env, artifacts_dir=reports))
    log = reports / seeded_env.task["run_id"] / seeded_env.task["task_id"] / "steps.jsonl"
    steps = [json.loads(line)["step"] for line in log.read_text(encoding="utf-8").splitlines()]
    assert steps[:2] == ["validation", "approval"]


def test_without_artifacts_dir_no_artifacts_are_returned(seeded_env, fake_test_run, monkeypatch):
    """ADR-0007 fallback: no artifacts_dir means an empty artifacts list, and no report files."""
    fake_test_run([("tests/test_api.py::PaymentTests::test_create", "passed")])
    monkeypatch.setattr(pipeline, "write_reports", lambda *a, **k: pytest.fail("no report files without artifacts_dir"))
    result = _call(seeded_env, _team4_config(seeded_env))
    assert result["artifacts"] == []
    assert "Verdict inconclusive" in result["outputs"]["summary"]  # the summary states the outcome


def test_base_commit_comes_from_team4_config(seeded_env, monkeypatch):
    """Team 4's trusted base_commit and repo_path reach the Tester's settings."""
    seen = {}
    real_agent = adapter.TesterAgent

    def spy(cfg, approvals=None, **kwargs):
        seen["cfg"] = cfg
        seen.update(kwargs)
        return real_agent(cfg, approvals=approvals, **kwargs)

    monkeypatch.setattr(adapter, "TesterAgent", spy)
    config = _team4_config(seeded_env)
    _call(seeded_env, config)
    assert seen["cfg"].repository.base_commit == config["base_commit"]
    assert str(seen["cfg"].repository.path) == str(seeded_env.repo)


@pytest.mark.parametrize("where", ["relative", "inside_repo", "blank"])
def test_invalid_artifacts_dir_fails_before_any_work(seeded_env, where):
    bad = {"relative": "reports", "inside_repo": str(seeded_env.repo / "reports"), "blank": " "}[where]
    config = {**_team4_config(seeded_env), "artifacts_dir": bad}
    result = _call(seeded_env, config)
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "artifacts_dir_invalid"
    assert not (seeded_env.repo / "reports").exists()


def test_rejected_envelope_with_ids_returns_a_failed_result(seeded_env):
    task = {**seeded_env.task, "contract_version": "9.9"}
    result = team4_run(task, str(seeded_env.repo), _team4_config(seeded_env))
    validate_result(result, artifacts_required=False)
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "unsupported_version"


def test_rejected_envelope_without_ids_raises(seeded_env):
    """With no run_id/task_id there is no one to address a result to; Team 4 records agent_error."""
    with pytest.raises(Exception, match="invalid_envelope|not_an_object"):
        team4_run({"agent": "tester"}, str(seeded_env.repo), _team4_config(seeded_env))


def test_team4_wrong_base_commit_fails_before_any_work(seeded_env):
    config = {**_team4_config(seeded_env), "base_commit": "f" * 40}
    result = _call(seeded_env, config)
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "commit_mismatch"
    assert result["outputs"]["defects"] == []


def test_an_unbuilt_provider_reaches_team4_as_a_failed_result(seeded_env, monkeypatch):
    """Contract section 5: with TESTER_LLM=gemini set where Team 4 runs us, the Tester returns
    failed / provider_unavailable that Team 4's validate_result accepts, not an exception."""
    cfg = seeded_env.cfg.model_copy(deep=True)
    cfg.llm.provider = "gemini"
    monkeypatch.setattr(adapter, "_base_config", lambda: cfg.model_copy(deep=True))
    result = _call(seeded_env, _team4_config(seeded_env))
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "provider_unavailable"
