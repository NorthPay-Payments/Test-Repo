"""The history scan needs Gitleaks 8.19.1 or newer (Team 4's 2026-12-10 report).

Team 4 ran the Tester with Ubuntu's apt Gitleaks 8.16.0. It has no `gitleaks git` command, so
the scan failed and the run said only "secret_history_scan_failed". Checked by hand against the
official releases: 8.16.0 and 8.18.4 have no `git` command, 8.19.0 fails on it, 8.19.1 works.
"""

import json
import subprocess

import pytest

from tester_agent import pipeline
from tester_agent.security import scan_git_history, secret_scan
from tests.contract import team4_contract


def _fake(monkeypatch, version_output, calls):
    """gitleaks prints version_output (or raises it); git and the scan itself succeed."""
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
        if args[1:] == ["version"]:
            if isinstance(version_output, BaseException):
                raise version_output
            return subprocess.CompletedProcess(args, 0, stdout=version_output, stderr="")
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as report:
            json.dump([], report)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)


@pytest.mark.parametrize(("output", "version"), [
    ("8.16.0\n", "8.16.0"),
    ("v8.18.4\n", "8.18.4"),
    ("8.19.0", "8.19.0"),
    ("7.6.1\n", "7.6.1"),
    ("\n  v8.16.0\n", "8.16.0"),
])
def test_a_gitleaks_older_than_8_19_1_does_not_run(tmp_path, monkeypatch, output, version):
    calls = []
    _fake(monkeypatch, output, calls)
    report = scan_git_history(tmp_path, "a" * 40)

    assert report == {"status": "not_run", "findings": [], "error": "gitleaks_too_old", "version": version}
    assert [args for args, _ in calls] == [["gitleaks", "version"]]  # nothing else ran


@pytest.mark.parametrize("output", ["8.19.1\n", "8.24.2\n", "v8.30.1\n", "8.20.0", "9.0.0\n", "10.0.0\n"])
def test_gitleaks_8_19_1_or_newer_runs_the_scan(tmp_path, monkeypatch, output):
    calls = []
    _fake(monkeypatch, output, calls)
    assert scan_git_history(tmp_path, "a" * 40) == {"status": "passed", "findings": []}
    assert any("--report-path" in args for args, _ in calls)


@pytest.mark.parametrize("output", [
    "dev\n", "", "version unknown", "8.19\n", "eight.19.1",
    OSError("no exec"), subprocess.TimeoutExpired("gitleaks", 30), ValueError("odd"),
])
def test_an_unreadable_version_lets_the_scan_decide(tmp_path, monkeypatch, output):
    calls = []
    _fake(monkeypatch, output, calls)
    assert scan_git_history(tmp_path, "a" * 40) == {"status": "passed", "findings": []}


def test_the_version_check_uses_the_scrubbed_environment(tmp_path, monkeypatch):
    calls = []
    _fake(monkeypatch, "8.24.2\n", calls)
    monkeypatch.setenv("GITLEAKS_CONFIG", "untrusted.toml")
    scan_git_history(tmp_path, "a" * 40)

    (args, kwargs), *_ = calls
    assert args == ["gitleaks", "version"]
    assert "GITLEAKS_CONFIG" not in kwargs["env"] and kwargs["env"]["GIT_CONFIG_NOSYSTEM"] == "1"
    assert kwargs["timeout"] == 30 and kwargs["check"] is False and kwargs["capture_output"] is True


def test_the_version_is_checked_only_after_the_base_commit_is_valid(tmp_path, monkeypatch):
    calls = []
    _fake(monkeypatch, "8.16.0\n", calls)
    assert scan_git_history(tmp_path, "not-a-commit")["error"] == "invalid_base_commit"
    assert calls == []


def test_the_minimum_version_is_8_19_1():
    assert secret_scan.GITLEAKS_MIN_VERSION == (8, 19, 1)


def test_the_run_names_both_versions(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    monkeypatch.setattr(secret_scan, "scan_git_history", lambda *_: {
        "status": "not_run", "findings": [], "error": "gitleaks_too_old", "version": "8.16.0"})
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
    assert result.errors[0].message == ("Gitleaks history scan did not run: Gitleaks 8.16.0 is too old; "
                                        "install 8.19.1 or newer from the Gitleaks releases on GitHub.")
    assert result.outputs.summary.startswith(result.errors[0].message)
    assert team4_contract.validate_result(result.to_dict(), env.task)


def test_gitleaks_missing_keeps_its_own_message(make_env, monkeypatch):
    env = make_env(commit_builder_change=False)
    monkeypatch.setattr(secret_scan, "scan_git_history", lambda *_: {
        "status": "not_run", "findings": [], "error": "gitleaks_unavailable"})
    result = pipeline.TesterAgent(env.cfg).run(env.task)

    assert (result.status, result.errors[0].code) == ("needs_clarification", "inconclusive")
    assert result.errors[0].message == "Gitleaks history scan did not run: Git or Gitleaks is unavailable."
