import json
import subprocess

import pytest

from tester_agent import adapter, pipeline
from tester_agent.config import load_config
from tester_agent.security import secret_scan
from tests.conftest import ROOT, git
from tests.contract import team4_contract
from tests.unit.test_secret_scan import needs_gitleaks

_REAL_SCAN = secret_scan.scan_git_history
_SYNTHETIC_SECRET = "ghp_" + "A1b2C3d4" * 4 + "Wxyz"
_RAW_OUTPUT = "synthetic private subprocess output"


def _events(env):
    path = env.cfg.artifacts.root / env.task["run_id"] / env.task["task_id"] / "steps.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _assert_no_verification_summary(result):
    assert result.outputs.tests_run == 0
    summary = result.outputs.summary
    assert "Zero tests ran (executed: 0, passed: 0, failed: 0, flaky: 0)." in summary
    assert "Test verification was not performed." in summary
    assert "Pytest, Bandit and changed-line secret scanning did not run." in summary
    assert "Changed-line coverage was not measured." in summary


def _forbid_prompt(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("History gate must stop before source reads or model initialization")

    monkeypatch.setattr(pipeline, "_source_files", unexpected)
    monkeypatch.setattr(pipeline, "ReplayLLM", unexpected)


def test_clean_history_runs_after_preflight_before_source_reads(make_env, monkeypatch, sandbox_off):
    env = make_env("correct", commit_builder_change=False)
    source_files = pipeline._source_files
    scanned = []

    def scan(repo, base):
        assert (repo, base) == (env.repo, env.head())
        assert _events(env)[-1]["step"] == "preflight"
        assert git(env.repo, "diff", "HEAD", "--", "app.py")
        scanned.append(True)
        return {"status": "passed", "findings": []}

    def read_source(repo):
        assert scanned == [True]
        return source_files(repo)

    monkeypatch.setattr(secret_scan, "scan_git_history", scan)
    monkeypatch.setattr(pipeline, "_source_files", read_source)
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert result.status == "blocked_by_guardrail"
    assert result.errors[0].code == "sandbox_unavailable"
    assert "Generated 6 test(s)" in result.outputs.summary
    events = [(entry["step"], entry["outcome"]) for entry in _events(env)]
    assert events[-6:] == [
        ("secret_history", "passed"), ("prompt_source_scan", "passed"),
        ("dependency_evidence", "collected"),
        ("package_approval", "passed"),
        ("generation", "passed"), ("sandbox", "blocked"),
    ]


@pytest.mark.parametrize(("scan_status", "status", "code", "outcome"), [
    ("findings", "blocked_by_guardrail", "secret_history_detected", "findings"),
    ("not_run", "needs_clarification", "inconclusive", "not_run"),
    ("error", "failed", "secret_history_scan_failed", "error"),
    ("passed", "failed", "secret_history_scan_failed", "error"),
])
def test_history_gate_blocks_before_model_and_does_not_echo_scan_payload(
    make_env, monkeypatch, capsys, scan_status, status, code, outcome
):
    env = make_env(commit_builder_change=False)
    payload = {
        "status": scan_status,
        "findings": [{"file": _SYNTHETIC_SECRET, "masked": _SYNTHETIC_SECRET}],
        "error": _RAW_OUTPUT,
    }
    monkeypatch.setattr(secret_scan, "scan_git_history", lambda *_: payload)
    _forbid_prompt(monkeypatch)

    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == (status, code)
    assert team4_contract.validate_result(result.to_dict(), env.task)
    assert (result.outputs.tests_run, result.metrics.iterations) == (0, 0)
    assert not result.outputs.defects and not result.artifacts
    assert "Prompt-source screening did not run." in result.outputs.summary
    _assert_no_verification_summary(result)
    event = _events(env)[-1]
    assert (event["step"], event["outcome"]) == ("secret_history", outcome)
    captured = capsys.readouterr()
    visible = result.model_dump_json() + json.dumps(_events(env)) + captured.out + captured.err
    assert _SYNTHETIC_SECRET not in visible and _RAW_OUTPUT not in visible


@pytest.mark.parametrize(("guardrail", "code"), [
    ("approval", "approval_missing"),
    ("branch", "protected_branch"),
    ("commit", "commit_mismatch"),
    ("write_scope", "no_test_write_scope"),
    ("missing_base", "inconclusive"),
])
def test_history_scan_waits_for_trusted_preflight(make_env, monkeypatch, guardrail, code):
    env = make_env(commit_builder_change=False)
    if guardrail == "approval":
        env.cfg.approvals.file.unlink()
    elif guardrail == "branch":
        env.task["inputs"]["repo_ref"]["branch"] = "main"
    elif guardrail == "commit":
        env.cfg.repository.base_commit = "f" * 40
    elif guardrail == "write_scope":
        env.task["constraints"]["allowed_paths"] = ["app.py"]
    else:
        env.cfg.repository.base_commit = None

    def unexpected(*args):
        pytest.fail("History scan must not run without trusted preflight inputs")

    monkeypatch.setattr(secret_scan, "scan_git_history", unexpected)
    _forbid_prompt(monkeypatch)
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert result.status != "succeeded"
    assert result.errors[0].code == code


@pytest.mark.parametrize("config_path", ["config/tester.config.yaml", "src/tester_agent/tester.config.yaml"])
def test_standalone_defaults_with_null_base_stop_before_history_scan(make_env, monkeypatch, config_path):
    env = make_env(commit_builder_change=False)
    cfg = load_config(ROOT / config_path, env={})
    assert cfg.repository.base_commit is None
    cfg.repository.path = env.repo
    cfg.approvals.file = env.cfg.approvals.file
    cfg.artifacts.root = env.cfg.artifacts.root

    def unexpected(*args):
        pytest.fail("Standalone history scanning requires an explicit trusted base commit")

    monkeypatch.setattr(secret_scan, "scan_git_history", unexpected)
    _forbid_prompt(monkeypatch)
    result = pipeline.TesterAgent(cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
    assert "trusted base_commit is missing" in result.errors[0].message
    assert cfg.repository.base_commit is None
    assert "Prompt-source screening did not run." in result.outputs.summary
    _assert_no_verification_summary(result)


def test_adapter_rejects_invalid_base_without_echoing_it(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    monkeypatch.setattr(adapter, "_base_config", lambda: env.cfg.model_copy(deep=True))
    _forbid_prompt(monkeypatch)
    approval, = json.loads(env.cfg.approvals.file.read_text(encoding="utf-8"))
    result = adapter.run(env.task, str(env.repo), {"approval": approval, "base_commit": _RAW_OUTPUT})

    assert team4_contract.validate_result(result, env.task)
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "invalid_base_commit"
    assert _RAW_OUTPUT not in json.dumps(result)


@needs_gitleaks
def test_real_history_scan_blocks_secret_in_uncommitted_patch(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    monkeypatch.setattr(secret_scan, "scan_git_history", _REAL_SCAN)
    _forbid_prompt(monkeypatch)
    app = env.repo / "app.py"
    with app.open("a", encoding="utf-8") as source:
        source.write(f'\nsynthetic_token = "{_SYNTHETIC_SECRET}"\n')
    app_before = app.read_bytes()
    status_before = env.status()
    index = env.repo / ".git" / "index"
    index_before = index.read_bytes()
    run_git_step = secret_scan._run

    def check_snapshot_environment(argv, code, **kwargs):
        if "status" in argv:
            assert kwargs["env"].get("GIT_DIR") not in (None, str(env.repo / ".git"))
            assert kwargs["env"].get("GIT_INDEX_FILE") not in (None, str(index))
        return run_git_step(argv, code, **kwargs)

    monkeypatch.setattr(secret_scan, "_run", check_snapshot_environment)

    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("blocked_by_guardrail", "secret_history_detected")
    assert _SYNTHETIC_SECRET not in result.model_dump_json() + json.dumps(_events(env))
    assert env.head() == env.cfg.repository.base_commit
    assert index.read_bytes() == index_before
    assert app.read_bytes() == app_before and env.status() == status_before


@needs_gitleaks
@pytest.mark.parametrize("location", ["source", "filename"])
def test_ignored_source_prompt_inputs_are_screened_after_clean_history(make_env, monkeypatch, location):
    env = make_env(commit_builder_change=False)
    monkeypatch.setattr(secret_scan, "scan_git_history", _REAL_SCAN)
    (env.repo / ".gitignore").write_text("ignored-*.py\n", encoding="utf-8")
    name = f"ignored-{_SYNTHETIC_SECRET}.py" if location == "filename" else "ignored-settings.py"
    candidate = env.repo / name
    text = f'SYNTHETIC_TOKEN = "{_SYNTHETIC_SECRET}"\n' if location == "source" else "PUBLIC_SETTING = 1\n"
    candidate.write_text(text, encoding="utf-8")
    assert git(env.repo, "check-ignore", "--", name) == name
    before = env.status()

    def unexpected(*args, **kwargs):
        pytest.fail("A source-derived secret reached prompt construction or replay")

    monkeypatch.setattr(pipeline, "build_prompt", unexpected)
    monkeypatch.setattr(pipeline.ReplayLLM, "generate", unexpected)
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("blocked_by_guardrail", "prompt_source_secret_detected")
    assert team4_contract.validate_result(result.to_dict(), env.task)
    assert result.metrics.iterations == 0 and not result.outputs.defects and not result.artifacts
    assert "Gitleaks history scan passed." in result.outputs.summary
    _assert_no_verification_summary(result)
    events = [(entry["step"], entry["outcome"]) for entry in _events(env)]
    assert events[-2:] == [("secret_history", "passed"), ("prompt_source_scan", "findings")]
    assert _SYNTHETIC_SECRET not in result.model_dump_json() + json.dumps(events)
    assert env.head() == env.cfg.repository.base_commit and env.status() == before


def test_history_finding_without_verified_location_requires_human_review(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    finding = {
        "file": "retired.py", "line": 3, "rule": "gitleaks", "severity": "critical", "masked": "[redacted]",
    }
    monkeypatch.setattr(secret_scan, "scan_git_history", lambda *_: {"status": "findings", "findings": [finding]})
    _forbid_prompt(monkeypatch)

    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("blocked_by_guardrail", "secret_history_detected")
    assert not result.outputs.defects
    assert "could not be attributed to a verified changed line" in result.outputs.summary
    assert "retired.py" not in result.model_dump_json() + json.dumps(_events(env))


def test_prompt_source_screen_error_stops_before_prompt(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    payload = {"status": "error", "findings": [], "error": _RAW_OUTPUT}
    monkeypatch.setattr(secret_scan, "scan_lines", lambda *args, **kwargs: payload)

    def unexpected(*args, **kwargs):
        pytest.fail("Prompt construction must not start on a screening error")

    monkeypatch.setattr(pipeline, "build_prompt", unexpected)
    monkeypatch.setattr(pipeline.ReplayLLM, "generate", unexpected)
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("failed", "prompt_source_scan_failed")
    assert result.metrics.iterations == 0
    assert "Gitleaks history scan passed." in result.outputs.summary
    _assert_no_verification_summary(result)
    assert _RAW_OUTPUT not in result.model_dump_json() + json.dumps(_events(env))


@needs_gitleaks
def test_real_history_scan_suppresses_tool_streams(make_env, monkeypatch, sandbox_off):
    env = make_env("correct", commit_builder_change=False)
    monkeypatch.setattr(secret_scan, "scan_git_history", _REAL_SCAN)
    run_step = secret_scan._run
    seen = []

    def inspect_streams(argv, code, **kwargs):
        if code == "gitleaks_failed":
            seen.append(True)
            assert kwargs.get("stdout") is subprocess.DEVNULL
            assert kwargs.get("stderr") is subprocess.DEVNULL
        return run_step(argv, code, **kwargs)

    monkeypatch.setattr(secret_scan, "_run", inspect_streams)
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert seen == [True]
    assert result.status == "blocked_by_guardrail"
    assert any(event["step"] == "secret_history" and event["outcome"] == "passed" for event in _events(env))


def test_adapter_blank_base_is_invalid_not_missing(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    monkeypatch.setattr(adapter, "_base_config", lambda: env.cfg.model_copy(deep=True))
    _forbid_prompt(monkeypatch)
    approval, = json.loads(env.cfg.approvals.file.read_text(encoding="utf-8"))
    result = adapter.run(env.task, str(env.repo), {"approval": approval, "base_commit": ""})

    assert team4_contract.validate_result(result, env.task)
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "invalid_base_commit"
