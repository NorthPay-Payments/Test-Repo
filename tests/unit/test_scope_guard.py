import os

import pytest

from tester_agent.guardrails import ScopeViolation, check_write, effective_write_roots


def test_write_roots_are_the_intersection_with_test_roots():
    assert effective_write_roots(["src/", "tests/"], ["tests/"]) == ["tests/"]
    assert effective_write_roots(["tests/generated/"], ["tests/"]) == ["tests/generated/"]
    assert effective_write_roots(["src/"], ["tests/"]) == []


def test_allowed_test_file(tmp_path):
    target = check_write(tmp_path, "tests/generated/test_ok.py", ["tests/"])
    assert target == (tmp_path / "tests/generated/test_ok.py").resolve()


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "../outside/test_x.py",
        "tests/../src/test_x.py",
        "tests\\test_x.py",
        "C:/tests/test_x.py",
        "src/northpay/test_x.py",  # outside write roots
        "tests/helpers.py",  # not a test module
        "tests/test_x.txt",
        "",
    ],
)
def test_unsafe_paths_are_blocked(tmp_path, path):
    with pytest.raises(ScopeViolation):
        check_write(tmp_path, path, ["tests/"])


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlink_escape_is_blocked(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "tests").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ScopeViolation, match="symlink"):
        check_write(repo, "tests/test_escape.py", ["tests/"])


# --- S2.1 additions ---------------------------------------------------------------------------

import subprocess

from tester_agent.guardrails import check_new_test_patch
from tester_agent.guardrails.preflight import commit_problem, protected_branch_problem


@pytest.mark.parametrize("allowed, roots", [
    (["tests"], ["tests/"]),
    (["./tests/"], ["tests/"]),
    (["."], []),                                   # "." is not a folder name we trust
    (["tests/test_refunds.py"], ["tests/test_refunds.py"]),
    (["tests/../src/"], []),
    (["/tests/"], []),
    (["app.py", "README.md"], []),
    (["src/", "tests/unit/", "tests/unit/"], ["tests/unit/"]),
])
def test_write_roots_more_cases(allowed, roots):
    assert effective_write_roots(allowed, ["tests/"]) == roots


@pytest.mark.parametrize("path", ["tests/test_ok.py", "tests/unit/refunds_test.py"])
def test_both_pytest_naming_styles_are_test_modules(tmp_path, path):
    assert check_write(tmp_path, path, ["tests/"]).name == path.rsplit("/", 1)[-1]


def test_a_single_allowed_file_is_the_only_writable_file(tmp_path):
    assert check_write(tmp_path, "tests/test_refunds.py", ["tests/test_refunds.py"])
    with pytest.raises(ScopeViolation):
        check_write(tmp_path, "tests/test_other.py", ["tests/test_refunds.py"])


def _new_file(path, body="def test_x():\n    assert True\n"):
    lines = body.splitlines()
    return (f"diff --git a/{path} b/{path}\nnew file mode 100644\nindex 0000000..1111111\n"
            f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n" + "".join(f"+{x}\n" for x in lines))


def test_generated_patch_only_adds_new_files(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_existing.py").write_text("def test_old():\n    assert True\n", encoding="utf-8")
    two_new = _new_file("tests/test_refunds.py") + _new_file("tests/unit/test_limits.py")
    assert check_new_test_patch(tmp_path, two_new, ["tests/"]) == ["tests/test_refunds.py", "tests/unit/test_limits.py"]

    modify = ("diff --git a/tests/test_existing.py b/tests/test_existing.py\nindex 1111111..2222222 100644\n"
              "--- a/tests/test_existing.py\n+++ b/tests/test_existing.py\n@@ -1,2 +1,3 @@\n"
              "+import pytest\n+pytestmark = pytest.mark.skip\n def test_old():\n")
    delete = ("diff --git a/tests/test_existing.py b/tests/test_existing.py\ndeleted file mode 100644\n"
              "--- a/tests/test_existing.py\n+++ /dev/null\n")
    rename = "diff --git a/tests/test_existing.py b/tests/test_renamed.py\nrename from tests/test_existing.py\n"
    for bad in (modify, delete, rename, _new_file("tests/test_existing.py"), _new_file("tests/conftest.py"),
                _new_file("app.py"), _new_file("tests/../app_test.py"), ""):
        with pytest.raises(ScopeViolation):
            check_new_test_patch(tmp_path, bad, ["tests/"])


@pytest.mark.parametrize("branch, blocked", [
    ("main", True), ("master", True), ("MAIN", True), ("refs/heads/main", True),
    ("feature/np-101", False), ("main-fix", False), ("feature/main", False),
])
def test_protected_branch_is_the_envelopes_target(branch, blocked):
    assert (protected_branch_problem(branch) is not None) is blocked


def _repo(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "user.name", "Synthetic Test")
    git("config", "user.email", "synthetic@example.invalid")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "base")
    return git("rev-parse", "HEAD")


def test_commit_check(tmp_path):
    head = _repo(tmp_path)
    assert commit_problem(tmp_path, head) is None
    assert commit_problem(tmp_path, None) is None            # standalone run: nothing to compare
    assert "not the expected" in commit_problem(tmp_path, "f" * 40)
    assert "Could not read" in commit_problem(tmp_path / "missing", head)
    # The Builder's uncommitted patch does not move HEAD, so it still matches.
    (tmp_path / "app.py").write_text("x = 2\n", encoding="utf-8")
    assert commit_problem(tmp_path, head) is None


def test_head_is_read_without_the_workspaces_monitor_hooks_or_global_config(tmp_path, monkeypatch):
    from tester_agent.tools import git as git_tools
    seen = {}
    def run(args, **kwargs):
        seen.update(args=args, env=kwargs["env"])
        return subprocess.CompletedProcess(args, 0, stdout="a" * 40)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    monkeypatch.setattr(git_tools.subprocess, "run", run)
    assert git_tools.head_commit(tmp_path) == "a" * 40
    assert "core.fsmonitor=false" in seen["args"]
    assert any(str(a).startswith("core.hooksPath=") for a in seen["args"])
    assert "GIT_DIR" not in seen["env"] and seen["env"]["GIT_CONFIG_NOSYSTEM"] == "1"


# --- Pinned by mutation testing (cosmic-ray run on #32) --------------------------------------

def test_a_modified_file_cannot_hide_before_a_new_one(tmp_path):
    """Each file in the patch is judged on its own block: an edit to an existing test followed
    by a new file must not borrow the new file's "new file mode" line."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_existing.py").write_text("def test_old():\n    assert True\n", encoding="utf-8")
    modify = ("diff --git a/tests/test_existing.py b/tests/test_existing.py\nindex 1111111..2222222 100644\n"
              "--- a/tests/test_existing.py\n+++ b/tests/test_existing.py\n@@ -1,2 +1,3 @@\n"
              "+import pytest\n def test_old():\n")
    with pytest.raises(ScopeViolation, match="test_existing"):
        check_new_test_patch(tmp_path, modify + _new_file("tests/test_new.py"), ["tests/"])
    with pytest.raises(ScopeViolation, match="test_existing"):
        check_new_test_patch(tmp_path, _new_file("tests/test_new.py") + modify, ["tests/"])


def test_one_bad_allowed_path_does_not_hide_the_good_ones():
    assert effective_write_roots(["/abs/", "tests/../x/", "tests/"], ["tests/"]) == ["tests/"]


def test_every_test_root_is_considered():
    assert effective_write_roots(["tests/", "spec/"], ["spec/", "tests/"]) == ["tests/", "spec/"]


@pytest.mark.parametrize("path", [5, None, b"tests/test_x.py"])
def test_a_non_string_path_is_a_scope_violation_not_a_crash(tmp_path, path):
    with pytest.raises(ScopeViolation):
        check_write(tmp_path, path, ["tests/"])


@pytest.mark.parametrize("path", ["tests/test_zzz.py", "tests/test_aaa.py", "tests/test_refunds.py.bak"])
def test_an_exact_file_root_matches_only_that_file(tmp_path, path):
    with pytest.raises(ScopeViolation):
        check_write(tmp_path, path, ["tests/test_refunds.py"])


@pytest.mark.parametrize("code, stdout", [(1, "a" * 40), (128, "a" * 40), (0, "not-a-commit")])
def test_head_is_unreadable_unless_git_succeeds_with_a_commit(tmp_path, monkeypatch, code, stdout):
    from tester_agent.tools import git as git_tools
    monkeypatch.setattr(git_tools.subprocess, "run",
                        lambda args, **kwargs: subprocess.CompletedProcess(args, code, stdout=stdout))
    assert git_tools.head_commit(tmp_path) is None


def test_each_file_block_is_checked_on_its_own_even_without_the_existence_backstop(tmp_path):
    """A modification block must fail as "not a new file" by itself, not only because the
    file already exists: here the modified file is absent, so only the block check can catch it."""
    ghost = ("diff --git a/tests/test_ghost.py b/tests/test_ghost.py\nindex 1111111..2222222 100644\n"
             "--- a/tests/test_ghost.py\n+++ b/tests/test_ghost.py\n@@ -1 +1,2 @@\n+x = 1\n def test_g():\n")
    for patch in (ghost + _new_file("tests/test_new.py"), _new_file("tests/test_new.py") + ghost):
        with pytest.raises(ScopeViolation, match="only add new files"):
            check_new_test_patch(tmp_path, patch, ["tests/"])


@pytest.mark.parametrize("wrong", ["0" * 40, "f" * 40])
def test_any_other_commit_is_a_mismatch(tmp_path, wrong):
    """Both a commit id that sorts before HEAD and one that sorts after it are mismatches."""
    _repo(tmp_path)
    assert "not the expected" in commit_problem(tmp_path, wrong)
