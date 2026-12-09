"""S2.2 T2.2.0 (sandbox for generated tests) and T2.2.3 (tool runner, read-only git wrapper)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tester_agent.guardrails.scope import ScopeViolation
from tester_agent.tools import (
    READ_ONLY,
    CommandRefused,
    GitRefused,
    Sandbox,
    SandboxUnavailable,
    run_command,
    run_git,
    sandbox,
)

PY = [sys.executable, "-c"]
ALLOWED = [PY]
REPORT = ("import json, os, pathlib, tempfile; print(json.dumps({'cwd': os.getcwd(), 'env': dict(os.environ), "
          "'home': str(pathlib.Path.home()), 'tmp': tempfile.gettempdir()}))")


@pytest.fixture
def workspace(tmp_path):
    """Team 4's workspace: the app with the Builder's uncommitted change, plus a .git folder."""
    ws = tmp_path / "workspace"
    (ws / "tests").mkdir(parents=True)
    (ws / "app.py").write_text("LIMIT = 500  # uncommitted Builder change\n", encoding="utf-8")
    (ws / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (ws / ".git").mkdir()
    (ws / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    return ws


def _report(box: Sandbox) -> dict:
    result = box.run([*PY, REPORT], timeout=60, allowed=ALLOWED)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


# --- T2.2.0: the sandbox -------------------------------------------------------------------

def test_generated_tests_run_in_a_temp_copy(workspace):
    with Sandbox(workspace) as box:
        box.add_test("tests/test_generated.py", "def test_g():\n    pass\n", ["tests/"])
        seen = _report(box)
        root = box.root
        assert Path(seen["cwd"]).resolve() == root
        assert (root / "app.py").read_text(encoding="utf-8") == "LIMIT = 500  # uncommitted Builder change\n"
        assert (root / "tests" / "test_generated.py").is_file()
        assert not (root / ".git").exists()  # no repository data to reach through git
    assert workspace not in root.parents and root not in workspace.parents
    assert not (workspace / "tests" / "test_generated.py").exists()  # Team 4's folder untouched
    assert not root.exists()  # removed afterwards


def test_sandbox_environment_has_no_secrets_or_real_home(workspace, monkeypatch):
    for key in ("GEMINI_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "NORTHPAY_REPO_PATH", "PYTHONPATH"):
        monkeypatch.setenv(key, "secret-value")
    monkeypatch.setenv("HTTPS_PROXY", "http://corp-proxy:8080")
    real_home = Path.home().resolve()
    with Sandbox(workspace) as box:
        seen = _report(box)
        assert "secret-value" not in json.dumps(seen["env"])
        assert Path(seen["home"]).resolve() == box.home and box.home != real_home
        assert Path(seen["tmp"]).resolve() == box.temp
        assert seen["env"]["HTTPS_PROXY"] == "http://127.0.0.1:9"  # best-effort block where unshare is missing
        assert seen["env"]["PYTHONNOUSERSITE"] == "1"


def test_no_sandbox_means_generated_tests_do_not_run(workspace, monkeypatch):
    ran = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: ran.append(a))

    def broken_copy(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(shutil, "copytree", broken_copy)
    with pytest.raises(SandboxUnavailable, match="could not copy"), Sandbox(workspace) as box:
        box.run([*PY, "print(1)"], timeout=5, allowed=ALLOWED)
    assert ran == []


def test_a_missing_workspace_gives_no_sandbox(tmp_path):
    with pytest.raises(SandboxUnavailable, match="not a folder"), Sandbox(tmp_path / "absent"):
        pass


def test_a_sandbox_inside_the_workspace_is_refused(workspace, monkeypatch):
    """A temp folder inside the workspace would copy into itself, and tests would write there."""
    inside = workspace / "tmp"
    inside.mkdir()
    monkeypatch.setattr(sandbox.tempfile, "mkdtemp", lambda prefix: str(inside / "box"))
    (inside / "box").mkdir()
    with pytest.raises(SandboxUnavailable, match="overlap"), Sandbox(workspace):
        pass
    assert not (inside / "box").exists()


def test_the_sandbox_is_only_usable_inside_its_with_block(workspace):
    box = Sandbox(workspace)
    with pytest.raises(SandboxUnavailable):
        box.run([*PY, "print(1)"], timeout=5, allowed=ALLOWED)


def test_symlinks_are_not_copied(workspace, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("do not read", encoding="utf-8")
    try:
        (workspace / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks need privileges on Windows")
    with Sandbox(workspace) as box:
        assert not (box.root / "link.txt").exists()


def test_generated_tests_outside_the_write_scope_are_refused(workspace):
    with Sandbox(workspace) as box:
        with pytest.raises(ScopeViolation):
            box.add_test("app.py", "x = 1\n", ["tests/"])
        with pytest.raises(ScopeViolation):
            box.add_test("tests/../app.py", "x = 1\n", ["tests/"])
        assert (box.root / "app.py").read_text(encoding="utf-8").startswith("LIMIT = 500")


def test_network_is_cut_where_the_platform_allows_it(workspace):
    with Sandbox(workspace) as box:
        if not box.network_isolated:
            pytest.skip("no unshare here; proxies are the only block (see network_isolated)")
        code = "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)"
        assert box.run([*PY, code], timeout=30, allowed=ALLOWED).returncode != 0


# --- T2.2.3: the tool runner ---------------------------------------------------------------

def test_tool_runner_uses_no_shell(tmp_path, monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen.update(argv=argv, **kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    run_command([*PY, "print(1)"], cwd=tmp_path, env={}, timeout=5, allowed=ALLOWED)
    assert isinstance(seen["argv"], list) and not seen.get("shell")
    with pytest.raises(CommandRefused, match="shell string"):
        run_command(f'{sys.executable} -c "print(1)" && echo hi', cwd=tmp_path, env={}, timeout=5, allowed=ALLOWED)


def test_tool_runner_times_out(tmp_path):
    result = run_command([*PY, "import time; time.sleep(30)"], cwd=tmp_path, env=dict(os.environ),
                         timeout=1, allowed=ALLOWED)
    assert result.timed_out and result.returncode is None and result.seconds < 20


def test_unlisted_command_is_refused(tmp_path):
    pytest_only = [[sys.executable, "-m", "pytest"]]
    for argv in ([*PY, "print(1)"], [sys.executable], ["pytest"], [sys.executable + "x", "-m", "pytest"]):
        with pytest.raises(CommandRefused, match="allowlist"):
            run_command(argv, cwd=tmp_path, env={}, timeout=5, allowed=pytest_only)
    with pytest.raises(CommandRefused, match="allowlist"):
        run_command([*PY, "print(1)"], cwd=tmp_path, env={}, timeout=5, allowed=[[]])  # empty prefix allows nothing


@pytest.mark.parametrize("argv", [[], [1, 2], ["python", 3]])
def test_a_command_must_be_a_list_of_strings(tmp_path, argv):
    with pytest.raises(CommandRefused, match="list of strings"):
        run_command(argv, cwd=tmp_path, env={}, timeout=5, allowed=ALLOWED)


@pytest.mark.parametrize("timeout", [0, -1, None, float("nan")])
def test_a_command_needs_a_positive_timeout(tmp_path, timeout):
    with pytest.raises(CommandRefused, match="timeout"):
        run_command([*PY, "print(1)"], cwd=tmp_path, env={}, timeout=timeout, allowed=ALLOWED)


def test_a_finished_command_reports_its_output(tmp_path):
    result = run_command([*PY, "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"],
                         cwd=tmp_path, env=dict(os.environ), timeout=30, allowed=ALLOWED)
    assert (result.returncode, result.stdout.strip(), result.stderr.strip(), result.timed_out) == (3, "out", "err", False)


# --- T2.2.3: the git wrapper ---------------------------------------------------------------

@pytest.mark.parametrize("args", [("commit", "-m", "x"), ("push",), ("merge", "main"), ("checkout", "main"),
                                  ("reset", "--hard"), ("apply", "p.diff"), ("config", "user.name", "x"),
                                  ("-c", "alias.x=!sh", "x"), ("-C", "..", "status"), ()])
def test_git_wrapper_cannot_commit_or_push(tmp_path, args):
    with pytest.raises(GitRefused):
        run_git(tmp_path, *args)


def test_git_wrapper_reads(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    result = run_git(tmp_path, "status", "--porcelain")
    assert result.returncode == 0
    assert "commit" not in READ_ONLY and "push" not in READ_ONLY


@pytest.mark.parametrize("args", [("diff", "--output=x.txt"), ("log", "--output", "x.txt"), ("show", "--output=../x")])
def test_git_wrapper_cannot_write_a_file(tmp_path, args):
    with pytest.raises(GitRefused, match="output"):
        run_git(tmp_path, *args)


def test_git_wrapper_never_runs_the_repos_diff_programs(tmp_path):
    """A workspace's own .git/config can name an external diff or textconv program."""
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    marker = tmp_path / "ran.txt"
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for key in ("user.name", "user.email"):
        subprocess.run(["git", "-C", str(repo), "config", key, "t@example.test"], check=True)
    program = f'"{sys.executable}" -c "open(r\'{marker}\', \'w\').close()"'
    subprocess.run(["git", "-C", str(repo), "config", "diff.external", program], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "diff.evil.textconv", program], check=True)
    (repo / ".gitattributes").write_text("*.txt diff=evil\n", encoding="utf-8")
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "x", "--no-verify"], check=True)
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    for args in (("diff",), ("log", "-p", "-1"), ("show", "HEAD")):
        assert run_git(repo, *args).returncode == 0
    assert not marker.exists()


# --- Gaps found by the cosmic-ray run on #38 -----------------------------------------------

def test_a_command_result_cannot_be_changed(tmp_path):
    result = run_command([*PY, "pass"], cwd=tmp_path, env=dict(os.environ), timeout=30, allowed=ALLOWED)
    with pytest.raises(AttributeError):
        result.returncode = 0


def test_seconds_is_the_real_elapsed_time(tmp_path):
    done = run_command([*PY, "pass"], cwd=tmp_path, env=dict(os.environ), timeout=30, allowed=ALLOWED)
    assert 0 < done.seconds < 30
    late = run_command([*PY, "import time; time.sleep(30)"], cwd=tmp_path, env=dict(os.environ),
                       timeout=1, allowed=ALLOWED)
    assert 1 <= late.seconds < 20
    assert isinstance(late.stdout, str) and isinstance(late.stderr, str)


def test_the_refusal_names_the_program(tmp_path):
    with pytest.raises(CommandRefused, match="not-on-the-list"):
        run_command(["not-on-the-list", "-x"], cwd=tmp_path, env={}, timeout=5, allowed=ALLOWED)


@pytest.fixture
def fake_linux(monkeypatch):
    """Pretend to be Linux with unshare installed; the probe's result is set per test."""
    sandbox._network_prefix.cache_clear()
    monkeypatch.setattr(sandbox.sys, "platform", "linux")
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: "/usr/bin/unshare" if name == "unshare" else None)
    yield
    sandbox._network_prefix.cache_clear()


@pytest.mark.parametrize("returncode, expected", [(0, True), (1, False), (-9, False)])
def test_unshare_is_used_only_when_its_probe_succeeds(fake_linux, monkeypatch, returncode, expected):
    probes = []

    def probe(argv, **kwargs):
        probes.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, returncode, b"", b"")

    monkeypatch.setattr(sandbox.subprocess, "run", probe)
    prefix = sandbox._network_prefix()
    assert prefix == (("/usr/bin/unshare", "--net", "--map-root-user", "--") if expected else ())
    argv, kwargs = probes[0]
    assert argv[:4] == ["/usr/bin/unshare", "--net", "--map-root-user", "--"]
    assert kwargs["timeout"] == 10 and kwargs["check"] is False and kwargs["capture_output"] is True


@pytest.mark.parametrize("error", [OSError("no"), subprocess.TimeoutExpired("unshare", 10)])
def test_a_failing_unshare_probe_means_no_isolation(fake_linux, monkeypatch, error):
    def probe(*args, **kwargs):
        raise error

    monkeypatch.setattr(sandbox.subprocess, "run", probe)
    assert sandbox._network_prefix() == ()


def test_unshare_is_never_tried_off_linux(monkeypatch):
    sandbox._network_prefix.cache_clear()
    monkeypatch.setattr(sandbox.sys, "platform", "win32")
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: "C:/unshare.exe")
    monkeypatch.setattr(sandbox.subprocess, "run", lambda *a, **k: pytest.fail("probe must not run"))
    try:
        assert sandbox._network_prefix() == ()
    finally:
        sandbox._network_prefix.cache_clear()


def test_the_probe_result_is_remembered(fake_linux, monkeypatch):
    calls = []
    monkeypatch.setattr(sandbox.subprocess, "run",
                        lambda argv, **k: calls.append(argv) or subprocess.CompletedProcess(argv, 0, b"", b""))
    sandbox._network_prefix()
    sandbox._network_prefix()
    assert len(calls) == 1


def test_the_allowlist_is_checked_before_unshare_is_added(workspace, monkeypatch):
    monkeypatch.setattr(sandbox, "_network_prefix", lambda: ("/usr/bin/unshare", "--net", "--"))
    seen = {}
    monkeypatch.setattr(sandbox, "_execute", lambda argv, **kw: seen.update(argv=argv, **kw))
    with Sandbox(workspace) as box:
        box.run([*PY, "print(1)"], timeout=5, allowed=ALLOWED)
        assert seen["argv"] == ["/usr/bin/unshare", "--net", "--", *PY, "print(1)"]
        assert seen["cwd"] == box.root and seen["env"]["HOME"] == str(box.home)
        assert box.network_isolated
        with pytest.raises(CommandRefused):
            box.run(["/usr/bin/unshare", "--net", "--", "sh"], timeout=5, allowed=ALLOWED)


def test_no_temporary_folder_means_no_sandbox(workspace, monkeypatch):
    def no_space(prefix):
        raise OSError("no space")

    monkeypatch.setattr(sandbox.tempfile, "mkdtemp", no_space)
    with pytest.raises(SandboxUnavailable, match="temporary folder"), Sandbox(workspace):
        pass


def test_a_generated_test_can_go_in_a_new_subfolder(workspace):
    with Sandbox(workspace) as box:
        path = box.add_test("tests/generated/deep/test_g.py", "def test_g():\n    pass\n", ["tests/"])
        assert path == box.root / "tests" / "generated" / "deep" / "test_g.py" and path.is_file()


@pytest.fixture
def repo(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for key in ("user.name", "user.email"):
        subprocess.run(["git", "-C", str(repo), "config", key, "t@example.test"], check=True)
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "first", "--no-verify"], check=True)
    return repo


def test_git_wrapper_passes_ordinary_flags_and_returns_text(repo):
    """Flags that sort before "--output" (--oneline, --name-only) must still work."""
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    (repo / "b.txt").write_text("new\n", encoding="utf-8")
    log = run_git(repo, "log", "--oneline")
    assert log.returncode == 0 and isinstance(log.stdout, str) and "first" in log.stdout
    assert run_git(repo, "diff", "--name-only").stdout.split() == ["a.txt"]
    assert run_git(repo, "status", "--porcelain").stdout.split() == ["M", "a.txt", "??", "b.txt"]


def test_a_failed_git_read_returns_its_code_instead_of_raising(repo):
    result = run_git(repo, "show", "no-such-commit")
    assert result.returncode != 0 and "no-such-commit" in result.stderr


def test_a_slow_command_takes_measurably_longer_than_a_quick_one(tmp_path):
    env = dict(os.environ)
    quick = run_command([*PY, "pass"], cwd=tmp_path, env=env, timeout=30, allowed=ALLOWED)
    slow = run_command([*PY, "import time; time.sleep(30)"], cwd=tmp_path, env=env, timeout=2, allowed=ALLOWED)
    assert slow.timed_out and 2 <= slow.seconds < 20  # the timeout, not a ratio of clock readings
    assert slow.seconds - quick.seconds > 1


@pytest.mark.parametrize("value, text", [(None, ""), (b"caf\xc3\xa9 \xff", "café \ufffd"), ("plain", "plain")])
def test_output_is_always_text(value, text):
    assert sandbox._text(value) == text


def test_a_sandbox_whose_path_sorts_before_the_workspace_is_fine(workspace, tmp_path, monkeypatch):
    """Only real overlap is refused; comparing paths as strings would refuse this one."""
    box_dir = tmp_path / "a-box"  # sorts before "workspace", but is not inside it
    box_dir.mkdir()
    monkeypatch.setattr(sandbox.tempfile, "mkdtemp", lambda prefix: str(box_dir))
    with Sandbox(workspace) as box:
        assert box.root == box_dir.resolve() / "repo"


def test_the_git_refusal_names_the_subcommand(tmp_path):
    with pytest.raises(GitRefused, match="git commit is not allowed"):
        run_git(tmp_path, "commit", "-m", "x")
