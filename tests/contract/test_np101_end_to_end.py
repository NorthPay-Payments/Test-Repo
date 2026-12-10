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
def run_np101(make_env, monkeypatch, isolated_sandbox):
    def run(variant, *, through_adapter=False):
        env = make_env(variant, commit_builder_change=False)
        run.env = env  # for reading the run's report files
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


def _report(env, result, kind):
    """A report file, found by type (never by position). URIs are relative to artifacts_dir."""
    uri = next(artifact.uri for artifact in result.artifacts if artifact.type == kind)
    return json.loads((env.cfg.artifacts.root / uri).read_text(encoding="utf-8"))


def test_correct_change_passes(run_np101):
    result = run_np101("correct")

    assert result.status == "succeeded", result.outputs.summary
    assert result.errors == [] and result.outputs.tests_run > 0
    assert not [d for d in result.outputs.defects if d.severity in ("critical", "high")]
    assert {"test_report", "defect_list", "coverage_report"} <= {a.type for a in result.artifacts}
    assert "Verdict pass" in result.outputs.summary
    env = run_np101.env
    checks = {c["name"]: c["status"] for c in _report(env, result, "test_report")["checks"]}
    assert checks["pytest"] == checks["static_analysis"] == checks["secret_scan"] == "passed"
    assert checks["sandbox_isolation"] == "passed" and checks["mutation"] == "not_run"
    coverage = _report(env, result, "coverage_report")
    assert coverage["changed_line_coverage"] >= env.cfg.checks.coverage_threshold


def test_team4_entry_point_reports_defects(run_np101):
    result = run_np101("seeded", through_adapter=True)

    assert result.status == "failed" and result.errors[0].code == "defects_found"
    assert result.outputs.tests_run > 0
    blocking = [d for d in result.outputs.defects if d.severity in ("critical", "high")]
    assert len(blocking) == 1, result.outputs.summary
    defect = blocking[0]
    assert defect.description.startswith("[functional][AC2]")
    assert "exactly_remaining_balance" in defect.description
    assert defect.file == "tests/test_np101_refunds_generated.py"
    assert defect.line is not None and defect.line > 0
    defects = _report(run_np101.env, result, "defect_list")
    assert [d["id"] for d in defects["defects"]] == [d.id for d in result.outputs.defects]
    failing = [t for t in _report(run_np101.env, result, "test_report")["tests"] if t["outcome"] == "failed"]
    nodeid = "tests/test_np101_refunds_generated.py::RefundCriteriaTests::test_refund_exactly_remaining_balance_is_accepted"
    assert [t["reproduce"] for t in failing] == [f"python -m pytest {nodeid}"]
