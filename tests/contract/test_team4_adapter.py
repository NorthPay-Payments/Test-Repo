"""S0.6: Team 4's entry point, tester_agent.adapter.run(task, repo_path, config).

The config dicts below mirror Team 4's make_config() in Govern-Repo orchestrator.py
(commit 0f4ac3c). Every result is checked with Team 4's own validate_result.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tester_agent import adapter, pipeline
from tester_agent.adapter import run as team4_run
from tester_agent.contract import validate_result
from tests.conftest import git

from ..unit.test_pipeline_wiring import ALL_LINES, PASSING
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


@pytest.mark.parametrize("approved", [None, [], ["requests"]])
def test_package_approval_passes_for_verified_allowed_imports(make_env, fake_test_run, tmp_path, approved):
    env = make_env("correct", commit_builder_change=False)
    app = env.repo / "app.py"
    (env.repo / "builder_helper.py").write_text("# Local helper module.\n", encoding="utf-8")
    with app.open("a", encoding="utf-8") as stream:
        stream.write("\nimport statistics\nimport builder_helper\n")
    assert "import statistics" in git(env.repo, "diff", "HEAD", "--", "app.py")
    before = env.head(), env.status(), app.read_bytes()
    index = (env.repo / ".git" / "index").read_bytes()
    fake_test_run(PASSING, ALL_LINES)
    reports = tmp_path / "reports"

    config = _team4_config(env, artifacts_dir=reports)
    if approved is None:
        config.pop("approved_dependencies")
    else:
        config["approved_dependencies"] = approved
    result = _call(env, config)

    assert result["status"] == "succeeded", result["outputs"]["summary"]
    assert result["errors"] == []
    assert result["outputs"]["tests_run"] == len(PASSING)
    assert "package_approval passed" in result["outputs"]["summary"]
    artifacts = {artifact["type"]: artifact["uri"] for artifact in result["artifacts"]}
    assert "generated_tests" in artifacts
    report = json.loads((reports / artifacts["test_report"]).read_text(encoding="utf-8"))
    checks = {check["name"]: check for check in report["checks"]}
    assert checks["package_approval"]["status"] == "passed"
    assert checks["package_approval"]["required"] is True
    assert all(check["status"] == "passed" for name, check in checks.items()
               if check["required"] and name != "package_approval")
    assert (env.repo / ".git" / "index").read_bytes() == index
    assert (env.head(), env.status(), app.read_bytes()) == before


@pytest.mark.parametrize("baseline", ["third-party", "loader", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml"])
def test_only_builder_dependency_changes_are_checked(make_env, fake_test_run, tmp_path, baseline):
    env = make_env("correct", commit_builder_change=False)
    app = env.repo / "app.py"
    builder = app.read_bytes()
    if baseline == "third-party":
        path = env.repo / "tests" / "test_api.py"
        source = path.read_text(encoding="utf-8")
        path.write_text(source + "\nimport pytest\nimport requests\n", encoding="utf-8")
    elif baseline == "loader":
        path = app
        loader = b"\nfrom importlib import import_module\nplugin = import_module('sample_existing')\n"
        app.write_bytes(git(env.repo, "show", "HEAD:app.py").encode("utf-8") + b"\n" + loader)
    else:
        path = env.repo / baseline
        configs = {"pytest.ini": "[pytest]\naddopts = -q\n",
                   "tox.ini": "[pytest]\naddopts = -q\n",
                   "setup.cfg": "[tool:pytest]\naddopts = -q\n",
                   "pyproject.toml": '[tool.pytest.ini_options]\naddopts = "-q"\n'}
        path.write_text(configs[baseline], encoding="utf-8")
    git(env.repo, "add", path.relative_to(env.repo).as_posix())
    git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "trusted base inputs")
    if baseline == "third-party":
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\n# Builder edit to an existing third-party test module.\n")
    elif baseline == "loader":
        app.write_bytes(builder + loader)
    else:
        path.write_text(configs[baseline].replace("-q", "-ra"), encoding="utf-8")
    fake_test_run(PASSING, ALL_LINES)
    config = _team4_config(env, artifacts_dir=tmp_path / "reports")
    config["approved_dependencies"] = []

    result = _call(env, config)

    assert result["status"] == "succeeded", result["outputs"]["summary"]
    assert "package_approval passed" in result["outputs"]["summary"]


@pytest.mark.parametrize("case, approved, status, code, reason", [
    ("external import", [], "blocked_by_guardrail", "unapproved_dependency", "sample_external"),
    ("repeated external import", [], "blocked_by_guardrail", "unapproved_dependency", "sample_external"),
    ("helper outside tests", [], "blocked_by_guardrail", "unapproved_dependency", "test_api"),
    ("new declaration", [], "blocked_by_guardrail", "unapproved_dependency", "sample-external"),
    ("new declaration", ["unrelated"], "blocked_by_guardrail", "unapproved_dependency", "sample-external"),
    ("external import", ["sample-distribution"], "needs_clarification", "inconclusive", "import mapping"),
    ("external import", ["sample-external"], "needs_clarification", "inconclusive", "import mapping"),
    ("external import", ["sample_external"], "needs_clarification", "inconclusive", "import mapping"),
    ("namespace import", ["sample_external"], "needs_clarification", "inconclusive", "import mapping"),
    ("namespace import", [], "needs_clarification", "inconclusive", "workspace path"),
    ("new declaration", ["sample-external"], "needs_clarification", "inconclusive", "new declaration"),
    ("new declaration", ["Sample_External"], "needs_clarification", "inconclusive", "new declaration"),
    ("external import", None, "needs_clarification", "inconclusive", "trusted approval list"),
    ("external import", "sample_external", "needs_clarification", "inconclusive", "trusted approval list"),
    ("pin change", ["sample-external"], "needs_clarification", "inconclusive", "changed declaration"),
    ("copy declaration", [], "needs_clarification", "inconclusive", "declared elsewhere"),
    ("rename declaration", [], "needs_clarification", "inconclusive", "changed declaration"),
    ("dynamic import", [], "needs_clarification", "inconclusive", "dynamic import"),
    ("aliased dynamic import", [], "needs_clarification", "inconclusive", "dynamic import"),
    ("changed dynamic import input", [], "needs_clarification", "inconclusive", "dynamic import"),
    ("unchanged dynamic loader", [], "needs_clarification", "inconclusive", "dynamic import"),
    ("pytest configuration", [], "needs_clarification", "inconclusive", "execution configuration"),
    ("pyproject pytest configuration", [], "needs_clarification", "inconclusive", "execution configuration"),
    ("mixed-case pyproject configuration", [], "needs_clarification", "inconclusive", "execution configuration"),
    ("shadowed pytest runner", [], "needs_clarification", "inconclusive", "execution configuration"),
    ("unsupported manifest", [], "needs_clarification", "inconclusive", "dependency evidence is incomplete"),
])
def test_package_approval_stops_before_generation(make_env, monkeypatch, tmp_path, case, approved, status, code, reason):
    env = make_env("correct", commit_builder_change=False)
    code_changes = {
        "external import": "import sample_external",
        "namespace import": "import sample_external",
        "helper outside tests": "import test_api",
        "dynamic import": "package = __import__('sample_external')",
        "aliased dynamic import": "from importlib import import_module as load\npackage = load('sample_external')",
    }
    if case == "namespace import":
        directory = env.repo / "sample_external" / "nested"
        directory.mkdir(parents=True)
        (directory / "helper.py").write_text("# No package initializer.\n", encoding="utf-8")
    if case in code_changes:
        with (env.repo / "app.py").open("a", encoding="utf-8") as stream:
            stream.write(f"\n{code_changes[case]}\n")
    elif case == "repeated external import":
        app = env.repo / "app.py"
        builder = app.read_bytes()
        existing = b"\ndef legacy_loader():\n    import sample_external\n"
        app.write_bytes(git(env.repo, "show", "HEAD:app.py").encode("utf-8") + b"\n" + existing)
        git(env.repo, "add", "app.py")
        git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "base import")
        app.write_bytes(builder + existing + b"\nimport sample_external\n")
    elif case == "changed dynamic import input":
        app = env.repo / "app.py"
        builder = app.read_text(encoding="utf-8")
        base = git(env.repo, "show", "HEAD:app.py")
        loader = "\npackage_name = {!r}\npackage = __import__(package_name)\n"
        app.write_text(base + "\n" + loader.format("math"), encoding="utf-8")
        git(env.repo, "add", "app.py")
        git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "base loader")
        app.write_text(builder + loader.format("sample_external"), encoding="utf-8")
    elif case == "unchanged dynamic loader":
        (env.repo / "loader.py").write_text(
            "from pathlib import Path\npackage = __import__(Path('package.txt').read_text())\n",
            encoding="utf-8",
        )
        setting = env.repo / "package.txt"
        setting.write_text("math", encoding="utf-8")
        git(env.repo, "add", "loader.py", "package.txt")
        git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "base loader")
        setting.write_text("sample_external", encoding="utf-8")
        assert git(env.repo, "diff", "HEAD", "--", "loader.py") == ""
    elif case == "pytest configuration":
        (env.repo / "pytest.ini").write_text("[pytest]\naddopts = -p sample_external\n", encoding="utf-8")
    elif case in {"pyproject pytest configuration", "mixed-case pyproject configuration"}:
        name = "PYPROJECT.TOML" if case.startswith("mixed-case") else "pyproject.toml"
        (env.repo / name).write_text('[tool.pytest.ini_options]\naddopts = "-p sample_external"\n', encoding="utf-8")
        if not (env.repo / "pyproject.toml").is_file():
            pytest.skip("this filesystem does not resolve the canonical name to the mixed-case file")
    elif case == "shadowed pytest runner":
        (env.repo / "pytest.py").write_text("# This must not replace the Tester's pytest.\n", encoding="utf-8")
    elif case == "unsupported manifest":
        (env.repo / "pyproject.toml").write_text('[project]\ndynamic = ["dependencies"]\n', encoding="utf-8")
    elif case == "rename declaration":
        (env.repo / "requirements-dev.txt").write_text("sample-external==1\n", encoding="utf-8")
        git(env.repo, "add", "requirements-dev.txt")
        git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "base dev manifest")
        git(env.repo, "mv", "requirements-dev.txt", "requirements.txt")
        assert "R100" in git(env.repo, "diff", "HEAD", "--name-status")
    else:
        manifest = env.repo / "requirements.txt"
        if case in {"pin change", "copy declaration"}:
            manifest.write_text("sample-external==1\n", encoding="utf-8")
            git(env.repo, "add", "requirements.txt")
            git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "base manifest")
        if case == "copy declaration":
            manifest = env.repo / "requirements-dev.txt"
        manifest.write_text("sample-external==2\n", encoding="utf-8")
    assert git(env.repo, "diff", "HEAD", "--", "app.py")
    before = env.head(), env.status(), (env.repo / "app.py").read_bytes()
    index = (env.repo / ".git" / "index").read_bytes()

    def unexpected(*args, **kwargs):
        pytest.fail("A violation or incomplete approval reached generation or execution")

    monkeypatch.setattr(pipeline, "generate_tests", unexpected)
    monkeypatch.setattr(pipeline, "_run_in_sandbox", unexpected)
    original_run = subprocess.run

    def read_only_git(argv, *args, **kwargs):
        assert Path(argv[0]).stem == "git", "A stopped run tried to start a non-Git process"
        return original_run(argv, *args, **kwargs)

    config = _team4_config(env, artifacts_dir=tmp_path / "reports")
    if approved == ["Sample_External"]:
        env.task["constraints"]["no_new_dependencies"] = False
    if approved is None:
        config.pop("approved_dependencies")
    else:
        config["approved_dependencies"] = approved
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", read_only_git)
        result = _call(env, config)

    assert (result["status"], result["errors"][0]["code"]) == (status, code)
    assert reason in result["outputs"]["summary"]
    assert result["outputs"]["tests_run"] == result["metrics"]["iterations"] == 0
    assert result["outputs"]["defects"] == [] and result["artifacts"] == []
    assert (env.repo / ".git" / "index").read_bytes() == index
    assert (env.head(), env.status(), (env.repo / "app.py").read_bytes()) == before


def test_sandbox_copy_mismatch_returns_inconclusive(make_env, monkeypatch, tmp_path):
    env = make_env("correct", commit_builder_change=False)
    before = env.status(), env.head(), (env.repo / ".git" / "index").read_bytes()
    copy = tmp_path / "test-copy"
    real_verify = pipeline.verify_dependency_inputs

    class MismatchedSandbox:
        network_isolated = True

        def __init__(self, *_args, **_kwargs):
            self.root = copy

        def __enter__(self):
            copy.mkdir()
            (copy / "mismatch.py").write_text("import unseen\n", encoding="utf-8")
            return self

        def __exit__(self, *_args):
            return None

        def add_trusted_file(self, *_args):
            pass

        def add_test(self, *_args):
            pass

    checked = []

    def record_verification(repo, expected):
        checked.append(repo)
        real_verify(repo, expected)

    def unexpected(*args, **kwargs):
        pytest.fail("A mismatched copy must never reach pytest")

    monkeypatch.setattr(pipeline, "Sandbox", MismatchedSandbox)
    monkeypatch.setattr(pipeline, "verify_dependency_inputs", record_verification)
    monkeypatch.setattr(pipeline, "run_tests", unexpected)
    result = _call(env, _team4_config(env, artifacts_dir=tmp_path / "reports"))

    assert checked == [env.repo, copy]
    assert (result["status"], result["errors"][0]["code"]) == ("needs_clarification", "inconclusive")
    assert result["metrics"]["iterations"] > 0 and result["outputs"]["tests_run"] == 0
    assert "Sandbox dependency inputs could not be verified" in result["outputs"]["summary"]
    assert "Package approval passed on the workspace" in result["outputs"]["summary"]
    assert not result["artifacts"] and not result["outputs"]["defects"]
    assert (env.status(), env.head(), (env.repo / ".git" / "index").read_bytes()) == before


@pytest.mark.parametrize("constraint", [True, False, None])
def test_generated_tests_do_not_receive_unverified_import_grants(make_env, monkeypatch, fake_test_run, tmp_path,
                                                                 constraint):
    env = make_env("correct", commit_builder_change=False)
    if constraint is None:
        env.task["constraints"].pop("no_new_dependencies")
    else:
        env.task["constraints"]["no_new_dependencies"] = constraint
    real_generate = pipeline.generate_tests
    seen = []

    def capture(*args, **kwargs):
        seen.append(kwargs.get("approved", frozenset()))
        return real_generate(*args, **kwargs)

    monkeypatch.setattr(pipeline, "generate_tests", capture)
    fake_test_run(PASSING, ALL_LINES)
    result = _call(env, _team4_config(env, artifacts_dir=tmp_path / "reports"))
    assert result["status"] == "succeeded"
    assert seen == [frozenset()]


@pytest.mark.parametrize("constraint", [True, False, None])
def test_listed_new_declaration_waits_for_builder_policy(make_env, monkeypatch, constraint):
    env = make_env("correct", commit_builder_change=False)
    if constraint is None:
        env.task["constraints"].pop("no_new_dependencies")
    else:
        env.task["constraints"]["no_new_dependencies"] = constraint
    (env.repo / "requirements.txt").write_text("requests\n", encoding="utf-8")

    def unexpected(*args, **kwargs):
        pytest.fail("The Tester constraint cannot settle approval of a new Builder declaration")

    monkeypatch.setattr(pipeline, "generate_tests", unexpected)
    result = _call(env, _team4_config(env))
    assert (result["status"], result["errors"][0]["code"]) == ("needs_clarification", "inconclusive")
    assert "new declaration" in result["outputs"]["summary"]


@pytest.mark.parametrize("changed_during", [
    "pytest", "static analysis", "patch preparation", "HEAD", "Git mode",
    pytest.param("POSIX mode", marks=pytest.mark.skipif(os.name != "posix", reason="requires POSIX permissions")),
    pytest.param("Windows mode", marks=pytest.mark.skipif(os.name != "nt", reason="requires Windows file attributes")),
])
def test_observed_post_copy_drift_cannot_publish_patch(make_env, fake_test_run, monkeypatch, tmp_path,
                                                      changed_during):
    env = make_env("correct", commit_builder_change=False)
    if changed_during == "Git mode":
        git(env.repo, "config", "core.filemode", "false")
    data = env.repo / "execution-input.bin"
    data.write_bytes(b"\x00before")
    if changed_during == "POSIX mode":
        data.chmod(0o600)
    fake_test_run(PASSING, ALL_LINES)
    name = {"pytest": "_run_in_sandbox", "static analysis": "_static_analysis",
            "patch preparation": "_tests_patch", "HEAD": "_tests_patch",
            "Git mode": "_tests_patch", "POSIX mode": "_tests_patch", "Windows mode": "_tests_patch"}[changed_during]
    original = getattr(pipeline, name)

    def change_after(*args, **kwargs):
        value = original(*args, **kwargs)
        if changed_during == "HEAD":
            git(env.repo, "-c", "user.name=t", "-c", "user.email=t@example.test",
                "commit", "--allow-empty", "-qm", "changed HEAD")
        elif changed_during == "Git mode":
            # Change only the index mode. Unlike update-index --chmod, this
            # never re-stages the uncommitted app.py contents from disk.
            blob = git(env.repo, "rev-parse", ":app.py")
            git(env.repo, "update-index", "--cacheinfo", f"100755,{blob},app.py")
            assert git(env.repo, "ls-files", "--stage", "--", "app.py").startswith(f"100755 {blob} ")
            assert "new mode 100755" in git(env.repo, "diff", "--cached", "HEAD", "--", "app.py")
        elif changed_during == "POSIX mode":
            # An untracked file's mode is absent from Git's diff. The byte content is unchanged.
            data.chmod(0o700)
            assert stat.S_IMODE(data.stat().st_mode) == 0o700
        elif changed_during == "Windows mode":
            data.chmod(stat.S_IREAD)
            assert not data.stat().st_mode & stat.S_IWRITE
        else:
            # Both versions have the same binary diff representation.
            data.write_bytes(b"\x00after")
        return value

    monkeypatch.setattr(pipeline, name, change_after)
    if changed_during == "pytest":
        def unexpected(*args, **kwargs):
            pytest.fail("Static analysis consumed a workspace which already drifted")

        monkeypatch.setattr(pipeline, "_static_analysis", unexpected)
    reports = tmp_path / "reports"
    try:
        result = _call(env, _team4_config(env, artifacts_dir=reports))
    finally:
        if changed_during == "Windows mode":
            data.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert result["status"] == "needs_clarification"
    assert result["errors"][0]["code"] == "inconclusive"
    assert "workspace inputs" in result["outputs"]["summary"].lower()
    assert not result["artifacts"]
    assert not list(reports.rglob("*.patch"))


def test_git_diff_timeout_returns_sanitized_inconclusive(make_env, monkeypatch):
    from tester_agent.guardrails import dependencies

    env = make_env("correct", commit_builder_change=False)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(["git", "diff", "private path"], 1, output="private output")

    monkeypatch.setattr(dependencies, "workspace_changes", timeout)
    monkeypatch.setattr(pipeline, "workspace_changes", timeout)
    result = _call(env, _team4_config(env))
    assert (result["status"], result["errors"][0]["code"]) == ("needs_clarification", "inconclusive")
    assert "private" not in json.dumps(result)
    assert result["outputs"]["tests_run"] == result["metrics"]["iterations"] == 0


def test_stdlib_name_unavailable_on_this_platform_does_not_pass(make_env, monkeypatch):
    env = make_env("correct", commit_builder_change=False)
    name = "pwd" if sys.platform == "win32" else "winreg"
    with (env.repo / "app.py").open("a", encoding="utf-8") as stream:
        stream.write(f"\nimport {name}\n")

    def unexpected(*args, **kwargs):
        pytest.fail("A platform-independent stdlib name did not prove an import target")

    monkeypatch.setattr(pipeline, "generate_tests", unexpected)
    result = _call(env, {**_team4_config(env), "approved_dependencies": []})
    assert (result["status"], result["errors"][0]["code"]) == ("blocked_by_guardrail", "unapproved_dependency")
    assert name in result["errors"][0]["message"]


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
    """Contract section 5: with TESTER_LLM=ollama set where Team 4 runs us, the Tester returns
    failed / provider_unavailable that Team 4's validate_result accepts, not an exception."""
    cfg = seeded_env.cfg.model_copy(deep=True)
    cfg.llm.provider = "ollama"
    monkeypatch.setattr(adapter, "_base_config", lambda: cfg.model_copy(deep=True))
    result = _call(seeded_env, _team4_config(seeded_env))
    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "provider_unavailable"
