"""S2.2 T2.2.1 and T2.2.2: the diff parser and the pytest runner, beyond the written-ahead
cases in test_execution_parsing.py."""

import json
import subprocess
import sys

import pytest

from tester_agent.execution import (
    DiffError,
    FileChange,
    PytestRun,
    TestCase,
    changed_line_coverage,
    changed_source_lines,
    parse_captured,
    parse_junit,
    parse_unified_diff,
    pytest_checks,
    run_pytest,
    run_tests,
    workspace_changes,
)
from tester_agent.execution.runner import (
    _checked_targets,
    _inside,
    _read_cases,
    _read_coverage,
    _read_junit,
)
from tester_agent.tools import CommandResult, Sandbox

# --------------------------------------------------------------------------- diff parser


def _diff(*files):
    return "".join(files)


def _file(path, hunks, header_extra=""):
    return (f"diff --git a/{path} b/{path}\n{header_extra}--- a/{path}\n+++ b/{path}\n" + hunks)


def test_lines_that_look_like_headers_inside_a_hunk_are_content():
    """An added line starting with '++' shows as '+++', a removed one with '--' as '---'."""
    diff = _file("app.py", "@@ -1,2 +1,2 @@\n---x = 1\n+++y = 2\n ok\n")
    assert parse_unified_diff(diff)["app.py"].added == {1: "++y = 2"}


def test_hunk_counts_end_the_hunk_and_numbering_follows_context():
    diff = _file("a.py", "@@ -1,3 +1,4 @@\n one\n-two\n+TWO\n+2b\n three\n@@ -10 +11,2 @@\n-ten\n+TEN\n+eleven\n")
    assert parse_unified_diff(diff)["a.py"].added == {2: "TWO", 3: "2b", 11: "TEN", 12: "eleven"}


def test_an_empty_line_in_a_hunk_is_blank_context():
    """diff.suppressBlankEmpty prints a blank context line with no leading space."""
    diff = _file("a.py", "@@ -1,3 +1,3 @@\n a\n\n-b\n+B\n")
    assert parse_unified_diff(diff)["a.py"].added == {3: "B"}


def test_no_newline_markers_are_skipped():
    diff = _file("a.py", "@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n\\ No newline at end of file\n")
    assert parse_unified_diff(diff)["a.py"].added == {1: "b"}


def test_new_deleted_binary_and_mode_only_files():
    diff = _diff(
        "diff --git a/new.py b/new.py\nnew file mode 100644\n--- /dev/null\n+++ b/new.py\n@@ -0,0 +1,2 @@\n+a\n+b\n",
        "diff --git a/old.py b/old.py\ndeleted file mode 100644\n--- a/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-a\n",
        "diff --git a/img.png b/img.png\nindex 1..2 100644\nBinary files a/img.png and b/img.png differ\n",
        "diff --git a/run.sh b/run.sh\nold mode 100644\nnew mode 100755\n",
    )
    changes = parse_unified_diff(diff)
    assert changes["new.py"].added == {1: "a", 2: "b"} and not changes["new.py"].deleted
    assert changes["old.py"].deleted and changes["old.py"].added == {}
    assert changes["img.png"].binary and changes["img.png"].added == {}
    assert changes["run.sh"] == FileChange("run.sh")


def test_a_renamed_file_is_keyed_by_its_new_path():
    diff = ("diff --git a/old.py b/new.py\nsimilarity index 90%\nrename from old.py\nrename to new.py\n"
            "--- a/old.py\n+++ b/new.py\n@@ -1 +1 @@\n-a\n+b\n")
    assert set(parse_unified_diff(diff)) == {"new.py"}


def test_quoted_paths_are_unquoted():
    diff = ('diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\n--- "a/caf\\303\\251.py"\n'
            '+++ "b/caf\\303\\251.py"\n@@ -0,0 +1 @@\n+x\n')
    assert list(parse_unified_diff(diff)) == ["café.py"]
    tab = 'diff --git "a/t\\tb.py" "b/t\\tb.py"\n--- "a/t\\tb.py"\n+++ "b/t\\tb.py"\n@@ -0,0 +1 @@\n+x\n'
    assert list(parse_unified_diff(tab)) == ["t\tb.py"]


@pytest.mark.parametrize("diff", [
    "not a diff\n",
    _file("a.py", "@@ -1,2 +1,2 @@\n a\n"),                       # hunk shorter than its counts
    _file("a.py", "@@ -1 +1 @@\n+a\n+b\n"),                        # more added lines than counted
    _file("a.py", "@@ bad @@\n+a\n"),
    "diff --git a/a.py b/a.py\n--- a.py\n+++ b.py\n",               # no a/ b/ prefixes
    'diff --git a/a.py b/a.py\n--- a/a.py\n+++ "b/\\q.py"\n',      # bad escape
    "diff --git a/x b/y z\n",                                       # no usable file name
])
def test_a_diff_that_does_not_parse_raises(diff):
    with pytest.raises(DiffError):
        parse_unified_diff(diff)


def test_empty_diff_means_no_changes():
    assert parse_unified_diff("") == {}


# --------------------------------------------------------------------------- the workspace


def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def workspace(tmp_path):
    repo = tmp_path / "ws"
    repo.mkdir()
    _git(repo, "init", "-q")
    for key, value in (("user.name", "t"), ("user.email", "t@invalid"), ("core.autocrlf", "false")):
        _git(repo, "config", key, value)
    (repo / "app.py").write_text("a = 1\nb = 2\n", encoding="utf-8")
    (repo / "staged.py").write_text("s = 1\n", encoding="utf-8")
    (repo / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo, _git(repo, "rev-parse", "HEAD").strip()


def test_workspace_changes_include_unstaged_staged_and_untracked_files(workspace):
    repo, base = workspace
    (repo / "app.py").write_text("a = 1\nb = 3\nc = 4\n", encoding="utf-8")
    (repo / "staged.py").write_text("s = 2\n", encoding="utf-8")
    _git(repo, "add", "staged.py")
    (repo / "pkg").mkdir()
    (repo / "pkg" / "new.py").write_text("x = 1\n\ny = 2\n", encoding="utf-8")
    (repo / "ignored.py").write_text("z = 1\n", encoding="utf-8")
    changes = workspace_changes(repo, base)
    assert changes["app.py"].added == {2: "b = 3", 3: "c = 4"}
    assert changes["staged.py"].added == {1: "s = 2"}
    assert changes["pkg/new.py"].added == {1: "x = 1", 2: "", 3: "y = 2"}
    assert "ignored.py" not in changes
    assert changed_source_lines(changes) == {"app.py": {2, 3}, "staged.py": {1}, "pkg/new.py": {1, 3}}


def test_workspace_config_cannot_change_the_diff_format(workspace):
    repo, base = workspace
    for key, value in (("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
                       ("diff.suppressBlankEmpty", "true"), ("core.quotePath", "true"), ("color.diff", "always")):
        _git(repo, "config", key, value)
    (repo / "app.py").write_text("a = 1\n\nb = 2\nc = 3\n", encoding="utf-8")
    (repo / "café.py").write_text("q = 1\n", encoding="utf-8")
    _git(repo, "add", "café.py")
    changes = workspace_changes(repo, base)
    assert changes["app.py"].added == {2: "", 4: "c = 3"}
    assert changes["café.py"].added == {1: "q = 1"}


def test_untracked_binary_large_and_linked_files_add_no_lines(workspace, tmp_path):
    repo, base = workspace
    (repo / "blob.bin").write_bytes(b"a\0b")
    (repo / "big.py").write_text("x = 1\n" * 400_000, encoding="utf-8")
    outside = tmp_path / "secret.py"
    outside.write_text("token = 1\n", encoding="utf-8")
    try:
        (repo / "link.py").symlink_to(outside)
    except OSError:
        pass  # Windows without the symlink privilege
    changes = workspace_changes(repo, base)
    assert changes["blob.bin"].binary and changes["big.py"].binary
    if "link.py" in changes:
        assert changes["link.py"].added == {}
    assert changed_source_lines(changes) == {}


def test_a_bad_base_commit_raises(workspace):
    repo, _ = workspace
    with pytest.raises(DiffError, match="git diff failed"):
        workspace_changes(repo, "0" * 40)


# --------------------------------------------------------------------------- source lines


def test_source_lines_skip_tests_non_python_and_comments():
    def change(path, *lines):
        return FileChange(path, dict(enumerate(lines, start=1)))

    changes = {c.path: c for c in [
        change("app.py", "x = 1", "   # note", "  ", "y = 2"),
        change("lib/test/helper.py", "h = 1"),
        change("lib/tests/helper.py", "h = 1"),
        change("lib/test_x.py", "t = 1"),
        change("lib/x_test.py", "t = 1"),
        change("lib/conftest.py", "c = 1"),
        change("README.md", "text"),
        change("lib/contest.py", "ok = 1"),
        FileChange("gone.py", {}, deleted=True),
    ]}
    assert changed_source_lines(changes) == {"app.py": {1, 4}, "lib/contest.py": {1}}
    assert changed_source_lines(changes, ["lib"]) == {"lib/contest.py": {1}}
    assert changed_source_lines(changes, ["lib/"]) == {"lib/contest.py": {1}}
    assert changed_source_lines(changes, ["."]) == changed_source_lines(changes)
    assert changed_source_lines(changes, ["li"]) == {}
    assert changed_source_lines(changes, []) == {}


# --------------------------------------------------------------------------- coverage


def test_lines_coverage_does_not_count_as_statements_are_left_out():
    coverage = {"files": {"a.py": {"executed_lines": [1], "missing_lines": [3]}}}
    pct, gaps = changed_line_coverage(coverage, {"a.py": {1, 2, 3}})  # line 2: a continuation line
    assert pct == 0.5 and gaps == {"a.py": [3]}


def test_windows_and_dot_slash_paths_match_the_diff():
    coverage = {"files": {"pkg\\a.py": {"executed_lines": [1]}, "./b.py": {"executed_lines": [2]}}}
    assert changed_line_coverage(coverage, {"pkg/a.py": {1}, "b.py": {2}}) == (1.0, {})


@pytest.mark.parametrize("coverage", [{}, {"files": []}, [], "x", {"files": None}])
def test_malformed_coverage_is_not_measured(coverage):
    assert changed_line_coverage(coverage, {"a.py": {1}}) == (None, {})


def test_no_measurable_changed_line_is_not_measured():
    coverage = {"files": {"a.py": {"executed_lines": [5], "missing_lines": []}}}
    assert changed_line_coverage(coverage, {"a.py": {1}}) == (None, {})
    assert changed_line_coverage(coverage, {}) == (None, {})


def test_a_fully_covered_file_has_no_gap_entry():
    coverage = {"files": {"a.py": {"executed_lines": [1, 2], "missing_lines": [9]},
                          "b.py": {"executed_lines": [], "missing_lines": [4]}}}
    assert changed_line_coverage(coverage, {"a.py": {1, 2}, "b.py": {4}, "c.py": set()}) == (2 / 3, {"b.py": [4]})


# --------------------------------------------------------------------------- JUnit


def _junit(*cases):
    return "<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>"


@pytest.mark.parametrize("text", [
    '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><testsuites/>',
    "<!entity a 'x'><testsuites/>",
])
def test_junit_with_a_doctype_or_entity_is_refused(text):
    with pytest.raises(ValueError, match="DOCTYPE or ENTITY"):
        parse_junit(text)


@pytest.mark.parametrize("text", ["<testsuites>", "", "not xml"])
def test_junit_that_does_not_parse_raises(text):
    with pytest.raises(ValueError, match="does not parse"):
        parse_junit(text)


def test_junit_without_file_attributes_is_refused():
    with pytest.raises(ValueError, match="xunit1"):
        parse_junit(_junit('<testcase classname="tests.test_a" name="test_x"/>'))


def test_junit_outcomes_messages_lines_and_paths():
    cases = {c.nodeid: c for c in parse_junit(_junit(
        '<testcase classname="tests.test_a" name="test_e" file="tests\\test_a.py" line="0">'
        '<error message="fixture broke">E   trace</error></testcase>',
        '<testcase classname="tests.test_a" name="test_fe" file="tests/test_a.py">'
        '<error message="teardown"/><failure message="assert 0"/></testcase>',
        '<testcase classname="other" name="test_p[a b]" file="tests/test_a.py" line="x"/>',
        f'<testcase classname="tests.test_a" name="test_long" file="tests/test_a.py"><failure>{"z" * 5000}</failure></testcase>',
    ))}
    error = cases["tests/test_a.py::test_e"]
    assert (error.outcome, error.message, error.line, error.file) == ("error", "fixture broke\nE   trace", 1, "tests/test_a.py")
    both = cases["tests/test_a.py::test_fe"]
    assert (both.outcome, both.message, both.line) == ("failed", "assert 0", None)
    assert cases["tests/test_a.py::test_p[a b]"].outcome == "passed"
    assert len(cases["tests/test_a.py::test_long"].message) == 2000


def test_a_test_reported_twice_keeps_its_worst_outcome():
    cases = parse_junit(_junit(
        '<testcase classname="t" name="test_x" file="t.py"/>',
        '<testcase classname="t" name="test_x" file="t.py"><error message="teardown"/></testcase>',
        '<testcase classname="t" name="test_x" file="t.py"><skipped/></testcase>',
    ))
    assert [(c.nodeid, c.outcome, c.message) for c in cases] == [("t.py::test_x", "error", "teardown")]


def test_each_tests_output_is_kept_apart_from_its_failure_message():
    """S4.3: what a test printed and logged (system-out, system-err), per test, for the card scan.
    A test reported twice keeps both outputs; a test that wrote nothing has no entry."""
    text = _junit(
        '<testcase classname="t" name="test_quiet" file="t.py"/>',
        '<testcase classname="t" name="test_log" file="t.py"><failure message="assert 0">E  trace</failure>'
        "<system-out>INFO app: charged</system-out><system-err>warn</system-err></testcase>",
        '<testcase classname="t" name="test_log" file="t.py"><error message="teardown"/>'
        "<system-out>teardown output</system-out><system-err/></testcase>",
    )
    assert parse_captured(text) == [("t.py::test_log", "INFO app: charged\nwarn\nteardown output")]
    logged = next(c for c in parse_junit(text) if c.nodeid == "t.py::test_log")
    assert "charged" not in logged.message


# --------------------------------------------------------------------------- reports on disk


def test_unreadable_reports_mean_no_results(tmp_path):
    bad = tmp_path / "junit.xml"
    bad.write_text("<testsuites>", encoding="utf-8")
    assert _read_cases(bad) == [] and _read_cases(tmp_path / "missing.xml") == []
    # No report means the output was not read: S4.3's scan is then not run, never a pass.
    assert _read_junit(bad) == ([], None) and _read_junit(tmp_path / "missing.xml") == ([], None)
    cov = tmp_path / "coverage.json"
    for text in ("{", "[]", '{"files": []}'):
        cov.write_text(text, encoding="utf-8")
        assert _read_coverage(cov) is None
    cov.write_text('{"files": {}}', encoding="utf-8")
    assert _read_coverage(cov) == {"files": {}}


def test_oversized_reports_are_not_read(tmp_path, monkeypatch):
    from tester_agent.execution import runner

    report = tmp_path / "junit.xml"
    report.write_text(_junit('<testcase classname="t" name="test_x" file="t.py"/>'), encoding="utf-8")
    assert len(_read_cases(report)) == 1
    monkeypatch.setattr(runner, "_MAX_REPORT_BYTES", 10)
    assert _read_cases(report) == []


@pytest.mark.parametrize("target", ["-p", "--rootdir=/", "", "a\0b", 3])
def test_targets_that_could_be_options_are_refused(target):
    with pytest.raises(ValueError, match="not a test node id"):
        _checked_targets([target])


def test_only_node_ids_naming_a_test_file_inside_the_copy_are_rerun(tmp_path):
    root = tmp_path / "root"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_a.py").write_text("", encoding="utf-8")
    (tmp_path / "outside.py").write_text("", encoding="utf-8")
    assert _inside(root, "tests/test_a.py::test_x[1]")
    for nodeid in ("../outside.py::t", str(tmp_path / "outside.py") + "::t", "tests/missing.py::t",
                   "-p::x", "tests::t", "", "tests/test_a.py::t\0"):
        assert not _inside(root, nodeid), nodeid


# --------------------------------------------------------------------------- check records


def _ran(returncode=1, timed_out=False, cases=()):
    return PytestRun(["pytest"], CommandResult(["pytest"], returncode, "", "", 0.1, timed_out), list(cases), None)


@pytest.mark.parametrize(("run", "status", "detail"), [
    (None, "not_run", "the tests did not run"),
    (_ran(None, True), "error", "pytest timed out"),
    (_ran(2), "error", "pytest exited with code 2"),
    (_ran(5), "error", "pytest exited with code 5"),
    (_ran(0), "error", "no test results (JUnit report missing, unreadable or empty)"),
    (_ran(0, cases=[TestCase("t::a", "passed", "", "t", 1), TestCase("t::s", "skipped", "", "t", 2)]), "passed", None),
    (_ran(1, cases=[TestCase("t::a", "failed", "", "t", 1)]), "findings", None),
    (_ran(1, cases=[TestCase("t::a", "error", "", "t", 1)]), "findings", None),
    (_ran(1, cases=[TestCase("t::a", "flaky", "", "t", 1, ["passed"])]), "findings", None),
    (_ran(1, cases=[TestCase("t::a", "passed", "", "t", 1)]), "error",
     "the JUnit report does not match pytest's exit code 1"),
    (_ran(0, cases=[TestCase("t::a", "failed", "", "t", 1)]), "error",
     "the JUnit report does not match pytest's exit code 0"),
])
def test_pytest_check_status(run, status, detail):
    isolation, check = pytest_checks(run, isolated=True)
    assert (isolation.name, isolation.status, isolation.required) == ("sandbox_isolation", "passed", True)
    assert (check.name, check.status, check.detail, check.required) == ("pytest", status, detail, True)


def test_an_unisolated_sandbox_is_a_required_check_not_run():
    isolation, _ = pytest_checks(None, isolated=False)
    assert (isolation.status, isolation.required) == ("not_run", True)
    assert "allow_unisolated" in isolation.detail


# --------------------------------------------------------------------------- real runs


APP = "def add(a, b):\n    return a + b\n\n\ndef unused(x):\n    return x * 2\n"
TESTS = '''\
import pathlib

from app import add


def test_ok():
    assert add(1, 2) == 3


def test_bad():
    assert add(1, 1) == 3


def test_flaky():
    marker = pathlib.Path("flaky.marker")
    first = not marker.exists()
    marker.write_text("x")
    assert not first


class TestGroup:
    def test_in_class(self):
        assert add(0, 0) == 0
'''


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / "tests" / "test_app.py").write_text(TESTS, encoding="utf-8")
    return root


def test_run_reports_each_test_and_coverage_in_the_sandbox(project):
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, timeout=120)
    outcomes = {c.nodeid: c.outcome for c in run.cases}
    assert outcomes == {"tests/test_app.py::test_ok": "passed", "tests/test_app.py::test_bad": "failed",
                        "tests/test_app.py::test_flaky": "failed",
                        "tests/test_app.py::TestGroup::test_in_class": "passed"}
    bad = next(c for c in run.cases if c.nodeid.endswith("test_bad"))
    assert bad.line == 10 and "assert" in bad.message
    assert run.argv[:3] == [sys.executable, "-m", "pytest"] and run.result.returncode == 1
    pct, gaps = changed_line_coverage(run.coverage, {"app.py": {1, 2, 5, 6}})
    assert pct == 0.75 and gaps == {"app.py": [6]}  # "def unused" runs on import; its body never does
    assert not (project / "flaky.marker").exists()  # it ran in the copy, never the workspace


def test_failures_are_rerun_and_settled(project):
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_tests(sandbox, flaky_reruns=2, timeout=120)
    cases = {c.nodeid.split("::")[-1]: c for c in run.cases}
    assert (cases["test_flaky"].outcome, cases["test_flaky"].reruns) == ("flaky", ["passed"])
    assert (cases["test_bad"].outcome, cases["test_bad"].reruns) == ("failed", ["failed", "failed"])
    assert cases["test_ok"].reruns == [] and run.coverage is not None and run.captured is not None
    assert [c.status for c in pytest_checks(run, isolated=sandbox.network_isolated)][1] == "findings"


def test_a_run_that_times_out_has_no_results(project):
    (project / "tests" / "test_slow.py").write_text("import time\n\ndef test_slow():\n    time.sleep(60)\n",
                                                   encoding="utf-8")
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, coverage=False, timeout=5)
    assert run.result.timed_out and run.cases == [] and run.coverage is None and run.captured is None
    assert pytest_checks(run, isolated=True)[1].status == "error"


def test_without_pytest_cov_coverage_is_not_measured(project, monkeypatch):
    from tester_agent.execution import runner

    monkeypatch.setattr(runner.importlib.util, "find_spec", lambda name: None)
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, timeout=120)
    assert run.coverage is None and not any("--cov" in arg for arg in run.argv) and run.cases


def test_a_report_the_tests_overwrite_counts_as_no_results(project):
    """Code under test can write the JUnit file; garbage there is no evidence, never a pass."""
    (project / "conftest.py").write_text(
        "import pathlib\n\ndef pytest_unconfigure(config):\n"
        "    xml = config.option.xmlpath\n"
        "    if xml:\n        pathlib.Path(xml).write_text('<!DOCTYPE x><x/>')\n", encoding="utf-8")
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, coverage=False, timeout=120)
    assert run.cases == [] and pytest_checks(run, isolated=True)[1].status == "error"


def test_what_each_test_printed_and_logged_is_captured_from_debug_up(project):
    """S4.3 (T4.3.2): stdout, stderr and log records at every level, kept per test and apart from
    the failure message, so a card number logged at INFO is seen. The failing test builds its
    record at run time, because a traceback quotes the test's source."""
    (project / "tests" / "test_output.py").write_text(
        "import logging\nimport sys\n\n\ndef test_writes():\n"
        "    print('to stdout')\n    sys.stderr.write('to stderr\\n')\n"
        "    logging.getLogger('app').debug('debug record')\n    logging.getLogger('app').info('info record')\n"
        "\n\ndef test_fails_after_logging():\n    logging.getLogger('app').warning('warning ' + 'record')\n"
        "    assert False\n", encoding="utf-8")
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, coverage=False, timeout=120)
    captured = dict(run.captured)
    for text in ("to stdout", "to stderr", "debug record", "info record"):
        assert text in captured["tests/test_output.py::test_writes"]
    assert "warning record" in captured["tests/test_output.py::test_fails_after_logging"]
    failed = next(c for c in run.cases if c.nodeid.endswith("test_fails_after_logging"))
    assert failed.outcome == "failed" and "warning record" not in failed.message


def test_coverage_report_is_json_with_relative_paths(project):
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, timeout=120)
    assert "app.py" in run.coverage["files"]
    json.dumps(run.coverage)


def test_a_forged_all_passed_report_is_not_evidence(project):
    """Code under test rewrites the report to say everything passed; pytest still exits 1."""
    forged = ('<testsuites><testsuite><testcase classname="t" name="test_ok" file="t.py"/>'
              "</testsuite></testsuites>")
    (project / "conftest.py").write_text(
        "import pathlib\n\n\ndef pytest_unconfigure(config):\n"
        "    xml = config.option.xmlpath\n"
        f"    if xml:\n        pathlib.Path(xml).write_text({forged!r})\n", encoding="utf-8")
    with Sandbox(project, allow_unisolated=True) as sandbox:
        run = run_pytest(sandbox, coverage=False, timeout=120)
    assert [c.outcome for c in run.cases] == ["passed"] and run.result.returncode == 1
    assert pytest_checks(run, isolated=True)[1].status == "error"


# --------------------------------------------------------------------------- mutation-test kills (diff parser)


def test_binary_deleted_and_mode_only_files_with_quoted_names():
    """git quotes non-ASCII names; such a file has no ---/+++ lines when binary or mode-only."""
    lines = [
        r'diff --git "a/caf\303\251.bin" "b/caf\303\251.bin"', "index 1..2 100644",
        r'Binary files "a/caf\303\251.bin" and "b/caf\303\251.bin" differ',
        r'diff --git a/plain.sh "b/\303\251.sh"', "old mode 100644", "new mode 100755",
        r'diff --git "a/x \"q\".py" b/y.py', "old mode 100644", "new mode 100755",
        r'diff --git "a/d\303\251l.py" "b/d\303\251l.py"', "deleted file mode 100644",
        r'--- "a/d\303\251l.py"', "+++ /dev/null", "@@ -1 +0,0 @@", "-a", ""]
    changes = parse_unified_diff("\n".join(lines))
    assert changes["café.bin"].binary
    assert changes["é.sh"] == FileChange("é.sh")
    assert changes["y.py"] == FileChange("y.py")
    assert changes["dél.py"].deleted and changes["dél.py"].added == {}
    # A name ending in an escaped backslash: the quote after "\\" still closes it.
    escaped = parse_unified_diff(r'diff --git "a/x\\" "b/x\\"' + "\nold mode 100644\nnew mode 100755\n")
    assert list(escaped) == ["x\\"]
    with pytest.raises(DiffError, match="unterminated"):
        parse_unified_diff('diff --git "a/x b/x\n')


def test_a_path_with_a_space_has_a_trailing_tab():
    diff = "diff --git a/my file.py b/my file.py\n--- a/my file.py\t\n+++ b/my file.py\t\n@@ -0,0 +1 @@\n+x\n"
    assert list(parse_unified_diff(diff)) == ["my file.py"]


def test_a_diff_without_a_final_newline_keeps_its_last_line():
    assert parse_unified_diff(_file("a.py", "@@ -0,0 +1 @@\n+x"))["a.py"].added == {1: "x"}


def test_long_diffs_parse_past_small_integer_caching():
    """Python reuses int objects only up to 256: an 'is' comparison would break past that."""
    big = _file("big.py", "@@ -0,0 +1,300 @@\n" + "".join(f"+line{n}\n" for n in range(300)))
    tail = _file("b.py", "@@ -1 +1 @@\n-a\n+b\n\\ No newline at end of file\n@@ -9 +9 @@\n-c\n+d\n")
    changes = parse_unified_diff(big + tail + _file("c.py", "@@ -0,0 +1 @@\n+z\n"))
    assert len(changes["big.py"].added) == 300 and changes["big.py"].added[300] == "line299"
    assert changes["b.py"].added == {1: "b", 9: "d"} and changes["c.py"].added == {1: "z"}
    with pytest.raises(DiffError, match="ends before"):
        parse_unified_diff(big + _file("d.py", "@@ -0,0 +1,2 @@\n+only one\n"))


def test_a_no_newline_marker_followed_by_another_file():
    diff = (_file("a.py", "@@ -1 +1 @@\n-a\n+b\n\\ No newline at end of file\n")
            + _file("b.py", "@@ -0,0 +1 @@\n+c\n"))
    assert set(parse_unified_diff(diff)) == {"a.py", "b.py"}


@pytest.mark.parametrize("hunk", [
    "@@ -1 +1 @@\n+a\n+b\n-c\n",      # an added line beyond the new count
    "@@ -1 +1 @@\n-a\n-b\n+c\n",      # a removed line beyond the old count
    "@@ -1 +2 @@\n-a\n x\n+c\n",      # context after the old side is used up
    "@@ -2 +1 @@\n+a\n x\n-b\n",      # context after the new side is used up
    "@@ -1 +1 @@\n\tx\n",             # not a hunk line at all
    "@@ -1 +1 @@\nxa\n+b\n",          # a letter is not a hunk line either
])
def test_hunk_lines_must_fit_the_counts(hunk):
    with pytest.raises(DiffError, match="unexpected line"):
        parse_unified_diff(_file("a.py", hunk))


def test_git_binary_patch_marks_a_binary_file():
    diff = "diff --git a/i.png b/i.png\nindex 1..2 100644\nGIT binary patch\n"
    assert parse_unified_diff(diff)["i.png"].binary


@pytest.mark.parametrize(("raw", "path"), [
    (r'"a/x\377"', "a/x�"),   # byte 255: an invalid UTF-8 byte, replaced
    (r'"a/\a12"', "a/\a12"),       # an escape letter followed by digits
    ('a/x"', 'a/x"'),              # unquoted: a trailing quote is part of the name
    (r'"a/\001"', "a/\x01"),
    (r'"\a\b\t\n\v\f\r\"\\"', '\a\b\t\n\v\f\r"\\'),  # every escape git writes
    (r'"a\n"', "a\n"),                 # an escape as the last character
    ('"', '"'),                        # one quote is not a quoted name
    ('""', ""),
])
def test_unquote(raw, path):
    from tester_agent.execution.diffparse import _unquote

    assert _unquote(raw) == path


@pytest.mark.parametrize("raw", [r'"a/x\"', r'"a/\12a"', r'"a/\q"'])
def test_a_bad_quoted_path_raises(raw):
    from tester_agent.execution.diffparse import _unquote

    with pytest.raises(DiffError, match="bad escape"):
        _unquote(raw)


def test_untracked_size_limit_is_exactly_two_megabytes(workspace):
    repo, base = workspace
    line = b"x = 1\n"  # bytes: write_text would turn \n into \r\n on Windows
    (repo / "at.py").write_bytes(line * (2_000_000 // len(line)) + b"y" * (2_000_000 % len(line)))
    (repo / "over.py").write_bytes(line * (2_000_000 // len(line)) + b"y" * (2_000_000 % len(line) + 1))
    changes = workspace_changes(repo, base)
    assert (repo / "at.py").stat().st_size == 2_000_000 and not changes["at.py"].binary
    assert changes["over.py"].binary


def test_a_link_inside_the_workspace_is_not_followed(workspace):
    repo, base = workspace
    try:
        (repo / "inner.py").symlink_to(repo / "app.py")
    except OSError:
        pytest.skip("no symlink privilege (Windows); runs on CI")
    change = workspace_changes(repo, base)["inner.py"]
    assert change.binary and change.added == {}


def test_a_failing_ls_files_raises(workspace, monkeypatch):
    from tester_agent.execution import diffparse

    repo, base = workspace
    real = diffparse.run_git

    def failing_ls_files(path, *args, **kwargs):
        result = real(path, *args, **kwargs)
        return result if args[0] != "ls-files" else subprocess.CompletedProcess(result.args, 128, "", "fatal")

    monkeypatch.setattr(diffparse, "run_git", failing_ls_files)
    with pytest.raises(DiffError, match="ls-files failed"):
        workspace_changes(repo, base)


def test_files_with_suffixes_sorting_after_py_are_not_source():
    changes = {"notes.txt": FileChange("notes.txt", {1: "x = 1"}), "run": FileChange("run", {1: "x"})}
    assert changed_source_lines(changes) == {}


# --------------------------------------------------------------------------- mutation-test kills (runner)


def test_reruns_go_in_batches_of_fifty_without_coverage(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from tester_agent.execution import runner

    (tmp_path / "t.py").write_text("", encoding="utf-8")
    failing = [TestCase(f"t.py::test_{n}", "failed", "", "t.py", n) for n in range(120)]
    calls = []

    def fake_run_pytest(sandbox, *, targets=None, coverage=True, timeout=0):
        calls.append((None if targets is None else list(targets), coverage))
        cases = failing if targets is None else [TestCase(t, "failed", "", "t.py", 1) for t in targets]
        return _ran(1, cases=cases)

    monkeypatch.setattr(runner, "run_pytest", fake_run_pytest)
    run = run_tests(SimpleNamespace(root=tmp_path), flaky_reruns=1, timeout=5)
    assert [(len(t) if t is not None else None, cov) for t, cov in calls] == [
        (None, True), (50, False), (50, False), (20, False)]
    assert calls[1][0][0] == "t.py::test_0" and calls[3][0][-1] == "t.py::test_119"
    assert all(c.reruns == ["failed"] for c in run.cases)


@pytest.mark.parametrize(("first", "second", "kept"), [
    ("<skipped/>", '<error message="e"/>', ("error", "e")),
    ('<error message="e"/>', '<failure message="f"/>', ("failed", "f")),
    ('<failure message="one"/>', '<failure message="two"/>', ("failed", "one")),
])
def test_a_test_reported_twice_keeps_the_worse_and_then_the_first(first, second, kept):
    (case,) = parse_junit(_junit(f'<testcase classname="t" name="x" file="t.py">{first}</testcase>',
                                 f'<testcase classname="t" name="x" file="t.py">{second}</testcase>'))
    assert (case.outcome, case.message) == kept


def test_a_class_in_a_one_letter_module():
    (case,) = parse_junit(_junit('<testcase classname="t.TestX" name="test_y" file="t.py"/>'))
    assert case.nodeid == "t.py::TestX::test_y"


def test_an_unimported_file_does_not_stop_later_files_being_measured():
    coverage = {"files": {"a.py": {"executed_lines": [1], "missing_lines": [2]}}}
    assert changed_line_coverage(coverage, {"new.py": {1}, "a.py": {1, 2}}) == (1 / 3, {"new.py": [1], "a.py": [2]})


def test_a_test_file_named_like_an_option_is_not_rerun(tmp_path):
    (tmp_path / "-p.py").write_text("", encoding="utf-8")
    assert not _inside(tmp_path, "-p.py::test_x")


def test_report_size_limit_is_inclusive(tmp_path, monkeypatch):
    from tester_agent.execution import runner

    report = tmp_path / "junit.xml"
    report.write_bytes(_junit('<testcase classname="t" name="test_x" file="t.py"/>').encode())
    monkeypatch.setattr(runner, "_MAX_REPORT_BYTES", report.stat().st_size)
    assert len(_read_cases(report)) == 1


def test_a_linked_report_is_not_read(tmp_path):
    real = tmp_path / "real.xml"
    real.write_text(_junit('<testcase classname="t" name="test_x" file="t.py"/>'), encoding="utf-8")
    try:
        (tmp_path / "junit.xml").symlink_to(real)
    except OSError:
        pytest.skip("no symlink privilege (Windows); runs on CI")
    assert _read_cases(tmp_path / "junit.xml") == []


def test_an_unreadable_report_means_no_results(tmp_path, monkeypatch):
    report = tmp_path / "junit.xml"
    report.write_text(_junit('<testcase classname="t" name="test_x" file="t.py"/>'), encoding="utf-8")

    def refuse(self, *args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(type(report), "read_text", refuse)
    assert _read_cases(report) == []


@pytest.mark.parametrize("header", [
    "diff --git a/z b/y",                 # unquoted names that differ: ambiguous
    'diff --git "x/a" "b/a"',             # quoted, but the left side lacks a/
    'diff --git "a/x' + "\\",             # ends inside a quoted name, on a backslash
])
def test_a_header_without_a_trustworthy_name_raises(header):
    with pytest.raises(DiffError):
        parse_unified_diff(header + "\nold mode 100644\nnew mode 100755\n")
