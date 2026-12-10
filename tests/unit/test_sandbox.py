"""S2.2 T2.2.0 (sandbox for generated tests) and T2.2.3 (tool runner, read-only git wrapper)."""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import sys
import time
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
from tester_agent.tools import git as git_module

# Most tests opt in to running without network isolation (allow_unisolated=True), because
# Windows and macOS have none; the fail-closed default is tested on its own below.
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
    with Sandbox(workspace, allow_unisolated=True) as box:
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
    with Sandbox(workspace, allow_unisolated=True) as box:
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
    with pytest.raises(SandboxUnavailable, match="could not copy"), Sandbox(workspace, allow_unisolated=True) as box:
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
    with pytest.raises(SandboxUnavailable, match="overlap"), Sandbox(workspace, allow_unisolated=True):
        pass
    assert not (inside / "box").exists()


def test_the_sandbox_is_only_usable_inside_its_with_block(workspace):
    box = Sandbox(workspace, allow_unisolated=True)
    with pytest.raises(SandboxUnavailable):
        box.run([*PY, "print(1)"], timeout=5, allowed=ALLOWED)


def test_symlinks_are_not_copied(workspace, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("do not read", encoding="utf-8")
    try:
        (workspace / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks need privileges on Windows")
    with Sandbox(workspace, allow_unisolated=True) as box:
        assert not (box.root / "link.txt").exists()


def test_generated_tests_outside_the_write_scope_are_refused(workspace):
    with Sandbox(workspace, allow_unisolated=True) as box:
        with pytest.raises(ScopeViolation):
            box.add_test("app.py", "x = 1\n", ["tests/"])
        with pytest.raises(ScopeViolation):
            box.add_test("tests/../app.py", "x = 1\n", ["tests/"])
        assert (box.root / "app.py").read_text(encoding="utf-8").startswith("LIMIT = 500")


def test_network_is_cut_where_the_platform_allows_it(workspace):
    """CI sets TESTER_REQUIRE_ISOLATION, so there this test fails instead of skipping."""
    with Sandbox(workspace, allow_unisolated=True) as box:
        if not box.network_isolated:
            if os.environ.get("TESTER_REQUIRE_ISOLATION"):
                pytest.fail("network isolation is required here but unshare is unavailable")
            pytest.skip("no unshare here; proxies are the only block (see network_isolated)")
        code = "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)"
        assert box.run([*PY, code], timeout=30, allowed=ALLOWED).returncode != 0
        # Its own PID namespace: the Tester's process (and its environment) is not visible.
        peek = f"import os; print(os.path.exists('/proc/{os.getpid()}/environ'), os.getpid())"
        assert box.run([*PY, peek], timeout=30, allowed=ALLOWED).stdout.split()[0] == "False"


def test_loopback_works_inside_the_isolated_sandbox(workspace):
    """Target_Repo's tests serve HTTP on 127.0.0.1: the cut network must still have loopback."""
    with Sandbox(workspace, allow_unisolated=True) as box:
        if not box.network_isolated:
            if os.environ.get("TESTER_REQUIRE_ISOLATION"):
                pytest.fail("network isolation is required here but unshare is unavailable")
            pytest.skip("no unshare here")
        code = ("import socket; s = socket.create_server(('127.0.0.1', 0)); "
                "c = socket.create_connection(s.getsockname(), timeout=3); a, _ = s.accept(); "
                "c.sendall(b'ok'); print(a.recv(2).decode())")
        done = box.run([*PY, code], timeout=30, allowed=ALLOWED)
        assert done.returncode == 0 and done.stdout.strip() == "ok", done.stderr


# --- T2.2.3: the tool runner ---------------------------------------------------------------

def test_tool_runner_uses_no_shell(tmp_path, monkeypatch):
    seen = {}
    real_popen = subprocess.Popen

    def spy(argv, **kwargs):
        seen.update(argv=argv, **kwargs)
        return real_popen(argv, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy)
    run_command([*PY, "print(1)"], cwd=tmp_path, env=dict(os.environ), timeout=30, allowed=ALLOWED)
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


UNSHARE = ("/usr/bin/unshare", "--net", "--map-root-user", "--pid", "--fork", "--mount-proc", "--kill-child", "--",
           sys.executable, "-I", "-c", sandbox._LOOPBACK_UP)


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
    assert prefix == (UNSHARE if expected else ())
    argv, kwargs = probes[0]
    assert argv[:len(UNSHARE)] == list(UNSHARE) and argv[len(UNSHARE):] == [sys.executable, "-c", "pass"]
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
    with Sandbox(workspace, allow_unisolated=True) as box:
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
    with pytest.raises(SandboxUnavailable, match="temporary folder"), Sandbox(workspace, allow_unisolated=True):
        pass


def test_a_generated_test_can_go_in_a_new_subfolder(workspace):
    with Sandbox(workspace, allow_unisolated=True) as box:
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
    with Sandbox(workspace, allow_unisolated=True) as box:
        assert box.root == box_dir.resolve() / "repo"


def test_the_git_refusal_names_the_subcommand(tmp_path):
    with pytest.raises(GitRefused, match="git commit is not allowed"):
        run_git(tmp_path, "commit", "-m", "x")


# --- PR #38 review (Nick): must-fix items and remaining mutation gaps ----------------------

def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _marker_program(marker: Path, passthrough: bool = False) -> str:
    """A command line git would run, which leaves ``marker`` behind if it ever runs."""
    body = f"open(r'{marker}', 'a').close()"
    if passthrough:
        body += "; import sys; sys.stdout.write(sys.stdin.read())"
    return f'"{sys.executable}" -c "{body}"'


def test_git_wrapper_never_runs_the_repos_filters(repo, tmp_path):
    """diff and status run a changed file's clean filter, named in .gitattributes and .git/config."""
    marker = tmp_path / "ran.txt"
    _git(repo, "config", "filter.evil.clean", _marker_program(marker, passthrough=True))
    _git(repo, "config", "filter.evil.smudge", _marker_program(marker, passthrough=True))
    _git(repo, "config", "filter.evil.required", "true")
    (repo / ".gitattributes").write_text("*.txt filter=evil\n", encoding="utf-8")
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    marker.unlink(missing_ok=True)
    for args in (("diff",), ("status", "--porcelain"), ("diff", "--stat")):
        assert run_git(repo, *args).returncode == 0, args
    assert not marker.exists()
    assert "a.txt" in run_git(repo, "status", "--porcelain").stdout


@pytest.mark.parametrize("args", [
    ("diff", "--ext-diff"), ("log", "-p", "--textconv"), ("show", "--ext-diff", "HEAD"),
    ("cat-file", "--textconv", "HEAD:a.txt"), ("cat-file", "--filters", "HEAD:a.txt"),
    ("cat-file", "--textc", "HEAD:a.txt"), ("diff", "--ext-d"), ("log", "--outp=x"), ("diff", "--ext-diff=1"),
])
def test_git_wrapper_refuses_flags_that_run_the_repos_programs(tmp_path, args):
    with pytest.raises(GitRefused, match="not allowed"):
        run_git(tmp_path, *args)


@pytest.mark.parametrize("arg", ["--oneline", "--name-only", "--", "--no-textconv", "--stat", "-p", "--format=%H"])
def test_harmless_flags_are_not_mistaken_for_refused_ones(arg):
    assert git_module._refused_option(arg) is None


def test_git_wrapper_does_not_write_the_index(repo):
    """git status refreshes stale timestamps in .git/index unless optional locks are off."""
    _git(repo, "config", "core.autocrlf", "false")  # the wrapper ignores system config
    (repo / "a.txt").write_bytes(b"one\n")
    _git(repo, "add", "a.txt")
    assert run_git(repo, "status", "--porcelain").stdout == ""  # clean: only the timestamp changes
    index = repo / ".git" / "index"
    before = index.read_bytes()
    stamp = (repo / "a.txt").stat().st_mtime + 100
    os.utime(repo / "a.txt", (stamp, stamp))  # same content, new timestamp
    assert run_git(repo, "status", "--porcelain").returncode == 0
    assert run_git(repo, "diff").returncode == 0
    assert index.read_bytes() == before


def test_a_filter_name_git_cannot_switch_off_is_refused(repo):
    _git(repo, "config", "filter.a=b.clean", "x")
    with pytest.raises(GitRefused, match="cannot safely switch off"):
        run_git(repo, "status")


def test_unreadable_filter_settings_are_refused(repo, monkeypatch):
    real = git_module.subprocess.run

    def broken_config(argv, **kwargs):
        if "config" in argv:
            return subprocess.CompletedProcess(argv, 3, "", "bad config")
        return real(argv, **kwargs)

    monkeypatch.setattr(git_module.subprocess, "run", broken_config)
    with pytest.raises(GitRefused, match="filter settings"):
        run_git(repo, "status")


_LEFTOVER = ("import subprocess, sys, time; "
             "subprocess.Popen([sys.executable, '-c', "
             "\"import time; time.sleep(2); open(r'{marker}', 'w').close()\"], "
             "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
             "{then}")


def test_a_timed_out_run_leaves_no_process_behind(tmp_path):
    marker = tmp_path / "late.txt"
    code = _LEFTOVER.format(marker=marker.as_posix(), then="time.sleep(30)")
    result = run_command([*PY, code], cwd=tmp_path, env=dict(os.environ), timeout=1, allowed=ALLOWED)
    assert result.timed_out
    time.sleep(3)  # the leftover would have written by now
    assert not marker.exists()


@pytest.mark.skipif(os.name != "posix", reason="the process group is killed after a normal exit on POSIX only")
def test_a_finished_run_leaves_no_process_behind(tmp_path):
    marker = tmp_path / "late.txt"
    code = _LEFTOVER.format(marker=marker.as_posix(), then="print('done')")
    result = run_command([*PY, code], cwd=tmp_path, env=dict(os.environ), timeout=20, allowed=ALLOWED)
    assert result.returncode == 0 and not result.timed_out
    time.sleep(3)
    assert not marker.exists()


def test_a_timed_out_run_keeps_what_it_printed(tmp_path):
    code = "import time; print('started', flush=True); time.sleep(30)"
    result = run_command([*PY, code], cwd=tmp_path, env=dict(os.environ), timeout=1, allowed=ALLOWED)
    assert result.timed_out and result.returncode is None
    assert result.stdout.splitlines() == ["started"]


@pytest.mark.parametrize("prefix, isolated", [(UNSHARE, True), ((), False)])
def test_network_isolation_is_detected_not_assumed(workspace, monkeypatch, prefix, isolated):
    """``is``, not truthiness: a bound method (a lost @property) is always truthy."""
    monkeypatch.setattr(sandbox, "_network_prefix", lambda: prefix)
    with Sandbox(workspace, allow_unisolated=True) as box:
        assert box.network_isolated is isolated


def test_a_sandbox_that_is_the_workspace_is_refused(workspace, monkeypatch):
    monkeypatch.setattr(sandbox.tempfile, "mkdtemp", lambda prefix: str(workspace))
    monkeypatch.setattr(sandbox.shutil, "rmtree", lambda *a, **k: None)  # never delete the workspace
    with pytest.raises(SandboxUnavailable, match="overlap"), Sandbox(workspace, allow_unisolated=True):
        pass
    assert (workspace / "app.py").exists()


def test_a_command_result_is_frozen(tmp_path):
    result = run_command([*PY, "pass"], cwd=tmp_path, env=dict(os.environ), timeout=30, allowed=ALLOWED)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.stdout = "changed"


def test_git_diff_outside_a_repository_is_refused(tmp_path):
    """Outside a repository, git diff compares any two files (--no-index)."""
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    with pytest.raises(GitRefused, match="not a git repository"):
        run_git(tmp_path, "diff", "a.txt", "b.txt")


def test_a_same_second_same_size_change_is_still_seen(repo):
    """git trusts a file's size and timestamp unless the file is as new as the index ("racy git").
    The index copy keeps its timestamp, so a same-size change made then is still seen."""
    _git(repo, "config", "core.autocrlf", "false")
    a, index = repo / "a.txt", repo / ".git" / "index"
    stamp = int(time.time()) - 10
    a.write_bytes(b"one" + bytes([10]))
    os.utime(a, (stamp, stamp))
    _git(repo, "add", "a.txt")  # the index now records size 4 and this timestamp
    a.write_bytes(b"two" + bytes([10]))  # same size, same timestamp: only the content differs
    os.utime(a, (stamp, stamp))
    os.utime(index, (stamp, stamp))  # as new as the file, so git must re-read it
    assert run_git(repo, "diff", "--name-only").stdout.split() == ["a.txt"]
    assert run_git(repo, "status", "--porcelain").stdout.split() == ["M", "a.txt"]


# --- Fail closed without isolation (Nick's proposal on #38, agreed) ------------------------

def test_no_isolation_means_no_sandbox(workspace, monkeypatch):
    """Without isolation a test could reach the network and read the Tester's environment."""
    monkeypatch.setattr(sandbox, "_network_prefix", lambda: ())
    monkeypatch.setattr(sandbox.tempfile, "mkdtemp", lambda prefix: pytest.fail("nothing may be copied"))
    with pytest.raises(SandboxUnavailable, match="no network isolation") as refused, Sandbox(workspace):
        pass
    assert "allow_unisolated" in str(refused.value) and "sysctl" in str(refused.value)


@pytest.mark.parametrize("opt_in", [False, "true", 1, "yes", None])
def test_only_a_real_true_opts_in(workspace, monkeypatch, opt_in):
    monkeypatch.setattr(sandbox, "_network_prefix", lambda: ())
    box = Sandbox(workspace, allow_unisolated=opt_in)
    with pytest.raises(SandboxUnavailable, match="no network isolation"), box:
        pass


def test_an_opted_in_sandbox_runs_and_says_it_is_not_isolated(workspace, monkeypatch):
    monkeypatch.setattr(sandbox, "_network_prefix", lambda: ())
    with Sandbox(workspace, allow_unisolated=True) as box:
        assert box.network_isolated is False
        assert box.run([*PY, "print(1)"], timeout=30, allowed=ALLOWED).stdout.strip() == "1"


def test_an_isolated_machine_needs_no_opt_in(workspace, monkeypatch):
    monkeypatch.setattr(sandbox, "_network_prefix", lambda: UNSHARE)
    with Sandbox(workspace) as box:
        assert box.network_isolated is True and box.root.is_dir()


# --- Gaps from the second cosmic-ray run on #38 --------------------------------------------

def test_seconds_on_a_normal_run_is_the_elapsed_time(tmp_path):
    """A ratio of clock readings (about 1.0) or a floor division would pass a loose bound."""
    done = run_command([*PY, "import time; time.sleep(1.2)"], cwd=tmp_path, env=dict(os.environ),
                       timeout=30, allowed=ALLOWED)
    assert done.returncode == 0 and not done.timed_out
    assert 1.2 <= done.seconds < 10


class _StuckPipes:
    """A killed command whose pipes a leftover process still holds open."""

    def communicate(self, timeout=None):
        raise subprocess.TimeoutExpired("cmd", timeout)


def test_a_killed_run_whose_pipes_stay_open_returns_no_output():
    assert sandbox._drain(_StuckPipes()) == (None, None)
