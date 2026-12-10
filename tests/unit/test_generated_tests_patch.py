"""Issue #65: after a pass, the generated tests go to Team 4 as a `generated_tests` patch (ADR-0007).

Team 4 reads the artifact, checks it (`check_scope`, `check_patch_readable`, `secret_scan_patch`)
and commits it on the feature branch with `git apply` (Govern-Repo `orchestrator.py`). Until
2026-12-10 the pipeline never wrote it, so none of our tests reached the branch. When a generated
test imports the Tester's request helper (#64), the helper goes in the same patch, or the
committed tests could not import it.
"""

import json
import re
import shutil
import subprocess
import sys

import pytest

from tester_agent import pipeline
from tester_agent.guardrails.scope import ScopeViolation, check_new_test_patch, check_write
from tester_agent.pipeline import TRUSTED_HELPER_PATH, TesterAgent, _imports_helper, _trusted_helper
from tester_agent.reporting import new_files_patch, write_generated_tests
from tests.conftest import git

GENERATED = "tests/test_np101_generated.py"
# Real tests for the correct NP-101 fixture, sent through the helper (so it must be committed too).
WITH_HELPER = (
    "from tester_http import send\nfrom test_api import ApiTestCase\n\n\nclass RefundTests(ApiTestCase):\n"
    "    def captured(self, amount):\n"
    "        _, _, created = send(self.port, 'POST', '/payments', {'amount': amount, 'currency': 'USD'})\n"
    "        send(self.port, 'POST', f\"/payments/{created['id']}/capture\")\n"
    "        return created['id']\n\n"
    "    # AC1: a refund above the balance returns 422.\n    def test_above(self):\n"
    "        pid = self.captured(100)\n"
    "        status, _, _ = send(self.port, 'POST', f'/payments/{pid}/refunds', {'amount': 100.01})\n"
    "        self.assertEqual(status, 422)\n\n"
    "    # AC2: a refund up to the balance is accepted.\n    def test_equal(self):\n"
    "        pid = self.captured(100)\n"
    "        status, _, _ = send(self.port, 'POST', f'/payments/{pid}/refunds', {'amount': 100})\n"
    "        self.assertTrue(200 <= status < 300)\n\n"
    "    # AC3: zero is rejected.\n    def test_zero(self):\n"
    "        pid = self.captured(100)\n"
    "        status, _, _ = send(self.port, 'POST', f'/payments/{pid}/refunds', {'amount': 0})\n"
    "        self.assertEqual(status, 422)\n"
)
WITHOUT_HELPER = (
    "from test_api import ApiTestCase\n\n\nclass T(ApiTestCase):\n"
    "    # AC1: x\n    def test_a(self):\n        self.assertEqual(self.call('GET', '/payments/nope')[0], 404)\n\n"
    "    # AC2: x\n    def test_b(self):\n        self.assertTrue(True)\n\n"
    "    # AC3: x\n    def test_c(self):\n        self.assertTrue(True)\n"
)
ALL_LINES = {"files": {"app.py": {"executed_lines": list(range(1, 400)), "missing_lines": []}}}


# --------------------------------------------------------------------------- the patch format

def test_a_patch_adds_each_file_in_git_format():
    assert new_files_patch({"tests/test_b.py": "b = 2\n", "tests/test_a.py": "a = 1\nx = 2\n"}) == (
        "diff --git a/tests/test_a.py b/tests/test_a.py\nnew file mode 100644\n--- /dev/null\n"
        "+++ b/tests/test_a.py\n@@ -0,0 +1,2 @@\n+a = 1\n+x = 2\n"
        "diff --git a/tests/test_b.py b/tests/test_b.py\nnew file mode 100644\n--- /dev/null\n"
        "+++ b/tests/test_b.py\n@@ -0,0 +1,1 @@\n+b = 2\n"
    )


def test_a_last_line_without_newline_is_marked():
    assert new_files_patch({"tests/test_a.py": "a = 1\nb"}).endswith(
        "@@ -0,0 +1,2 @@\n+a = 1\n+b\n\\ No newline at end of file\n")


def test_an_empty_file_is_refused():
    with pytest.raises(ValueError, match="empty"):
        new_files_patch({"tests/test_a.py": ""})


CONTENTS = {
    "plain": "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(1)\n",
    "no final newline": "x = 1\ny = 2",
    "crlf": "x = 1\r\ny = 2\r\n",
    "form feed and blank lines": "x = 1\n\x0c\n\n\ny = 2\n",
    "unicode": "s = 'café – €'\n",
    "one line": "x = 1\n",
}


@pytest.mark.parametrize("content", CONTENTS.values(), ids=CONTENTS.keys())
def test_git_apply_recreates_every_file_byte_for_byte(tmp_path, content):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")  # check the patch, not this machine's git settings
    patch = new_files_patch({"tests/test_a.py": content, "tests/test_b.py": "b = 1\n"})
    subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=repo, input=patch.encode("utf-8"), check=True)
    assert (repo / "tests" / "test_a.py").read_bytes() == content.encode("utf-8")
    assert (repo / "tests" / "test_b.py").read_bytes() == b"b = 1\n"


# Team 4's checks on our patch (Govern-Repo sandbox.patch_paths, guardrails.check_patch_readable
# and check_scope), copied here so a change in our format that they cannot read fails our tests.
def _team4_paths(patch_text):
    return sorted(set(re.findall(r"^diff --git a/\S+ b/(\S+?)\r?$", patch_text, re.MULTILINE)))


def test_team4_reads_the_paths_of_our_patch():
    patch = new_files_patch({GENERATED: WITH_HELPER, TRUSTED_HELPER_PATH: _trusted_helper()})
    assert _team4_paths(patch) == [GENERATED, TRUSTED_HELPER_PATH]
    assert all(p.startswith("tests/") for p in _team4_paths(patch))


def test_write_generated_tests_writes_the_patch_exactly(tmp_path):
    patch = new_files_patch({"tests/test_a.py": "x = 1\r\n"})
    artifact = write_generated_tests(tmp_path, "run-1", "t-1", patch)
    assert artifact == {"type": "generated_tests", "uri": "run-1/t-1/generated_tests.patch"}
    assert (tmp_path / artifact["uri"]).read_bytes() == patch.encode("utf-8")
    with pytest.raises(ValueError, match="single folder names"):
        write_generated_tests(tmp_path, "..", "t-1", patch)


# --------------------------------------------------------------------------- the scope exception

def test_only_a_named_extra_file_may_be_something_other_than_a_test_module(tmp_path):
    (tmp_path / "tests").mkdir()
    with pytest.raises(ScopeViolation, match="only writes test modules"):
        check_write(tmp_path, TRUSTED_HELPER_PATH, ["tests/"])
    assert check_write(tmp_path, TRUSTED_HELPER_PATH, ["tests/"], extra_names=frozenset({"tester_http.py"})) \
        == (tmp_path / "tests" / "tester_http.py").resolve()
    with pytest.raises(ScopeViolation, match="only writes test modules"):
        check_write(tmp_path, "tests/other.py", ["tests/"], extra_names=frozenset({"tester_http.py"}))
    with pytest.raises(ScopeViolation, match="outside the write scope"):
        check_write(tmp_path, "app/tester_http.py", ["tests/"], extra_names=frozenset({"tester_http.py"}))


def test_the_patch_check_uses_the_exception_and_still_refuses_existing_files(tmp_path):
    (tmp_path / "tests").mkdir()
    patch = new_files_patch({TRUSTED_HELPER_PATH: _trusted_helper()})
    with pytest.raises(ScopeViolation):
        check_new_test_patch(tmp_path, patch, ["tests/"])
    extra = frozenset({"tester_http.py"})
    assert check_new_test_patch(tmp_path, patch, ["tests/"], extra_names=extra) == [TRUSTED_HELPER_PATH]
    (tmp_path / TRUSTED_HELPER_PATH).write_text("mine\n", encoding="utf-8")
    with pytest.raises(ScopeViolation, match="already exists"):
        check_new_test_patch(tmp_path, patch, ["tests/"], extra_names=extra)


@pytest.mark.parametrize(("source", "expected"), [
    ("from tester_http import send\n", True),
    ("import tester_http\n", True),
    ("import tester_http as h\n", True),
    ("from tester_http.x import y\n", False),  # not a package
    ("def f():\n    from tester_http import send\n", True),
    ("from test_api import ApiTestCase\n", False),
    ("import tester_https\n", False),
    ("from .tester_http import send\n", False),
    ("x = 'from tester_http import send'\n", False),
])
def test_imports_helper(source, expected):
    assert _imports_helper(source) is expected


# --------------------------------------------------------------------------- the pipeline

class _Scripted:
    def __init__(self, reply):
        self.reply, self.tokens_used = reply, 0

    def generate(self, prompt):
        return self.reply


def _reply(content):
    return json.dumps({"files": [{"path": GENERATED, "content": content}]})


@pytest.fixture
def env(make_env, monkeypatch):
    def build(content, cases=None, coverage=ALL_LINES):
        environment = make_env("correct", commit_builder_change=False)
        monkeypatch.setattr(pipeline, "_client", lambda *_: _Scripted(_reply(content)))
        names = ["test_above", "test_equal", "test_zero"] if "RefundTests" in content else ["test_a", "test_b", "test_c"]
        klass = "RefundTests" if "RefundTests" in content else "T"
        environment.cases = cases or [(f"{GENERATED}::{klass}::{n}", "passed") for n in names]
        return environment
    return build


def _patch(env, result):
    uri = next(a.uri for a in result.artifacts if a.type == "generated_tests")
    return (env.cfg.artifacts.root / uri).read_text(encoding="utf-8")


def test_a_pass_returns_the_tests_and_the_helper_they_import(env, fake_test_run):
    e = env(WITH_HELPER)
    fake_test_run(e.cases, ALL_LINES)
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status == "succeeded", result.outputs.summary
    assert [a.type for a in result.artifacts][-1] == "generated_tests"
    patch = _patch(e, result)
    assert patch == new_files_patch({GENERATED: WITH_HELPER, TRUSTED_HELPER_PATH: _trusted_helper()})
    assert not (e.repo / GENERATED).exists() and not (e.repo / TRUSTED_HELPER_PATH).exists()  # never written


def test_tests_without_the_helper_ship_alone(env, fake_test_run):
    e = env(WITHOUT_HELPER)
    fake_test_run(e.cases, ALL_LINES)
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status == "succeeded", result.outputs.summary
    assert _patch(e, result) == new_files_patch({GENERATED: WITHOUT_HELPER})


def test_the_projects_own_helper_file_is_never_shipped_over(env, fake_test_run):
    e = env(WITH_HELPER)
    (e.repo / TRUSTED_HELPER_PATH).write_text(_trusted_helper(), encoding="utf-8")  # committed by an earlier task
    fake_test_run(e.cases, ALL_LINES)
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status == "succeeded", result.outputs.summary
    assert _patch(e, result) == new_files_patch({GENERATED: WITH_HELPER})


@pytest.mark.parametrize("outcome", ["failed", "error"])
def test_no_patch_without_a_pass(env, fake_test_run, outcome):
    e = env(WITHOUT_HELPER)
    fake_test_run([(e.cases[0][0], outcome), *e.cases[1:]], ALL_LINES)
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status != "succeeded"
    assert "generated_tests" not in [a.type for a in result.artifacts]


def test_no_patch_on_an_inconclusive_run(env, fake_test_run):
    e = env(WITHOUT_HELPER)
    fake_test_run(e.cases, {"files": {"app.py": {"executed_lines": [], "missing_lines": list(range(1, 400))}}})
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status == "needs_clarification"
    assert "generated_tests" not in [a.type for a in result.artifacts]


def test_no_patch_without_reports(env, fake_test_run):
    e = env(WITHOUT_HELPER)
    fake_test_run(e.cases, ALL_LINES)
    result = TesterAgent(e.cfg, reports=False).run(e.envelope())
    assert result.status == "succeeded" and result.artifacts == []


def test_a_patch_that_fails_the_scope_check_is_never_a_pass(env, fake_test_run, monkeypatch):
    e = env(WITHOUT_HELPER)
    fake_test_run(e.cases, ALL_LINES)

    def refuse(*_args, **_kwargs):
        raise ScopeViolation("'tests/x.py' already exists: existing tests are never replaced")

    monkeypatch.setattr(pipeline, "check_new_test_patch", refuse)
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status == "failed"
    assert [x.code for x in result.errors] == ["test_generation_failed"]
    assert "could not be packaged for the branch: 'tests/x.py' already exists" in result.errors[0].message
    assert result.artifacts == [] and result.outputs.tests_run == 3


def test_team4_can_apply_and_run_what_we_return(env, fake_test_run, tmp_path):
    """Team 4's path: commit the Builder's change, `git apply` our patch, run its check command."""
    e = env(WITH_HELPER)
    fake_test_run(e.cases, ALL_LINES)
    result = TesterAgent(e.cfg).run(e.envelope())
    assert result.status == "succeeded", result.outputs.summary
    branch = tmp_path / "branch"
    shutil.copytree(e.repo, branch)
    git(branch, "config", "core.autocrlf", "false")
    git(branch, "add", "--all")
    git(branch, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "builder")
    subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=branch, input=_patch(e, result).encode("utf-8"),
                   check=True)
    run = subprocess.run(check=False, args=[sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=branch,
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    assert "Ran " in run.stderr and "OK" in run.stderr
    assert (branch / TRUSTED_HELPER_PATH).read_text(encoding="utf-8") == _trusted_helper()
