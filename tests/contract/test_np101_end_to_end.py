import json

import pytest

from tester_agent import adapter
from tester_agent.contract import validate_result
from tester_agent.pipeline import TesterAgent
from tests.conftest import ROOT, git

from . import team4_contract

pytestmark = pytest.mark.integration


def _workspace_files(repo):
    return {
        path.relative_to(repo): path.read_bytes()
        for path in repo.rglob("*")
        if path.is_file() and path.relative_to(repo).parts[0] != ".git"
    }


@pytest.fixture
def run_np101(make_env, monkeypatch):
    def run(variant, *, through_adapter=False):
        env = make_env(variant, commit_builder_change=False)
        env.cfg.llm.provider = "replay"
        base = git(env.repo, "rev-parse", "main")
        assert env.cfg.repository.base_commit == env.head() == base
        before = _workspace_files(env.repo)
        fixture = ROOT / "tests" / "fixtures" / f"builder_change_{variant}" / "app.py"
        assert (env.repo / "app.py").read_bytes() == fixture.read_bytes()
        patch = git(env.repo, "diff", "HEAD", "--", "app.py")
        assert patch and not git(env.repo, "diff", "--cached")
        status = env.status()

        if through_adapter:
            monkeypatch.setattr(adapter, "_base_config", lambda: env.cfg.model_copy(deep=True))
            approval, = json.loads(env.cfg.approvals.file.read_text(encoding="utf-8"))
            raw_result = adapter.run(env.task, str(env.repo), {
                "approval": approval,
                "base_commit": base,
                "artifacts_dir": str(env.cfg.artifacts.root),
                "check_commands": ["python -m unittest discover -s tests"],
            })
            assert team4_contract.validate_result(raw_result, env.task)
        else:
            raw_result = TesterAgent(env.cfg).run(env.envelope())

        assert env.head() == base
        assert env.status() == status
        assert git(env.repo, "diff", "HEAD", "--", "app.py") == patch
        assert _workspace_files(env.repo) == before
        result = validate_result(raw_result)
        assert (result.run_id, result.task_id) == (env.task["run_id"], env.task["task_id"])
        assert result.metrics.iterations == 1
        return result

    return run


@pytest.mark.parametrize(("variant", "through_adapter"), [("correct", False), ("seeded", True)])
def test_np101_missing_checks_are_inconclusive(run_np101, variant, through_adapter):
    result = run_np101(variant, through_adapter=through_adapter)

    assert result.status == "needs_clarification"
    assert result.errors[0].code == "inconclusive"
    assert result.outputs.tests_run == 0 and not result.outputs.defects and not result.artifacts
    assert "Generated 6 test(s)" in result.outputs.summary
    assert "Zero tests ran (executed: 0, passed: 0, failed: 0, flaky: 0)." in result.outputs.summary
    assert "Test verification was not performed." in result.outputs.summary
    assert "Gitleaks history scan passed; changed-line secret scanning did not run" in result.outputs.summary
    for reason in (
        "required check pytest is not_run",
        "required check static_analysis is not_run",
        "required check secret_scan is not_run",
        "changed-line coverage not measured",
    ):
        assert reason in result.outputs.summary


class _ChecksNotRun(Exception):
    """The exact pending S2.4 result, after contract and workspace checks."""


_PENDING_VERDICT = pytest.mark.xfail(
    strict=True,
    raises=_ChecksNotRun,
    reason="S2.2 runner and diff parser and S2.3 defect/report integration are pending",
)


def _raise_if_checks_not_run(result):
    reasons = (
        "required check pytest is not_run: S2.2 runner unavailable; "
        "required check static_analysis is not_run: verified changed lines unavailable; "
        "required check secret_scan is not_run: Gitleaks history scan passed; "
        "changed-line secret scanning did not run; "
        "changed-line coverage not measured"
    )
    summary = (
        "Generated 6 test(s) in 1 file(s) covering AC1, AC2, AC3 (prompt test_generation.v1); "
        "running them is not implemented yet. "
        "Zero tests ran (executed: 0, passed: 0, failed: 0, flaky: 0). "
        f"Test verification was not performed. {reasons}."
    )
    if (
        result.status == "needs_clarification"
        and [error.model_dump() for error in result.errors] == [{"code": "inconclusive", "message": reasons}]
        and result.outputs.model_dump() == {"tests_run": 0, "defects": [], "summary": summary}
        and result.artifacts == []
        and result.metrics.iterations == 1
        and result.metrics.tokens == 0
    ):
        raise _ChecksNotRun(summary)


@pytest.mark.parametrize("unexpected", ["error", "defect", "artifact", "check_message"])
def test_unexpected_np101_result_is_not_an_expected_failure(run_np101, unexpected):
    data = run_np101("seeded", through_adapter=True).model_dump()
    if unexpected == "error":
        data["errors"].append({"code": "unexpected", "message": "Unexpected result detail"})
    elif unexpected == "defect":
        data["outputs"]["defects"].append({
            "id": "D1", "severity": "low", "description": "[functional][AC2] Unexpected defect",
        })
    elif unexpected == "artifact":
        data["artifacts"].append({"type": "summary", "uri": "unexpected.json"})
    else:
        data["errors"][0]["message"] += "; unexpected check outcome"
    result = validate_result(data)

    _raise_if_checks_not_run(result)


@_PENDING_VERDICT
def test_correct_change_passes(run_np101):
    result = run_np101("correct")
    _raise_if_checks_not_run(result)

    assert result.status == "succeeded", result.outputs.summary
    assert result.errors == [] and result.outputs.tests_run > 0
    assert {"test_report", "defect_list"} <= {artifact.type for artifact in result.artifacts}


@_PENDING_VERDICT
def test_team4_entry_point_reports_defects(run_np101):
    result = run_np101("seeded", through_adapter=True)
    _raise_if_checks_not_run(result)

    assert result.status == "failed" and result.errors[0].code == "defects_found"
    assert result.outputs.tests_run > 0
    assert any(
        defect.description.startswith("[functional][AC2]")
        and "exactly_remaining_balance" in defect.description
        and defect.file
        and defect.line is not None and defect.line > 0
        for defect in result.outputs.defects
    )
