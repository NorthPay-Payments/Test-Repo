import importlib.util
import json
import subprocess
import sys

import pytest

from tester_agent.security.static_analysis import classify_bandit, run_bandit


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "app.py"
    path.write_text("x = 1\n", encoding="utf-8")
    return path


def _report(results=None, errors=None):
    return json.dumps({"results": results or [], "errors": errors or []})


def _issue(path, **changes):
    item = {"filename": str(path), "line_number": 1, "test_id": "B101",
            "issue_severity": "MEDIUM", "issue_confidence": "HIGH",
            "issue_text": "synthetic secret message", "code": "synthetic secret source"}
    item.update(changes)
    return item


def _mock_bandit(monkeypatch, stdout, code=0):
    def run(args, **kwargs):
        assert "--ignore-nosec" in args and "--ini" in args
        assert kwargs.get("shell", False) is False
        assert "synthetic secret" not in str(args)
        try:
            payload = json.loads(stdout)
            if isinstance(payload, dict) and "metrics" not in payload:
                payload["metrics"] = {**{name: {} for name in args[args.index("--") + 1:]}, "_totals": {}}
            output = json.dumps(payload)
        except ValueError:
            output = stdout
        return subprocess.CompletedProcess(args, code, stdout=output, stderr="synthetic secret stderr")
    monkeypatch.setattr("tester_agent.security.static_analysis.subprocess.run", run)


def test_clean_and_no_python_changes_are_distinct(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report())
    assert run_bandit(tmp_path, ["app.py"])["status"] == "passed"
    assert run_bandit(tmp_path, []) == {"status": "not_applicable", "findings": []}


def test_findings_are_normalized_and_source_is_not_exposed(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source)]), 1)
    result = run_bandit(tmp_path, ["app.py"])
    assert result == {"status": "findings", "findings": [{
        "rule": "B101", "severity": "medium", "confidence": "high", "file": "app.py", "line": 1,
    }]}
    assert "synthetic secret" not in repr(result)


@pytest.mark.parametrize("payload,code", [
    ("not json", 0), ("{}", 0), (_report(errors=[{"reason": "synthetic secret"}]), 0),
    (_report(), 1), (_report([{"bad": "item"}]), 1),
    (_report([{"filename": "app.py", "line_number": 1, "test_id": "B101",
              "issue_severity": "UNKNOWN", "issue_confidence": "HIGH"}]), 1),
    (_report([{"filename": "app.py", "line_number": 1, "test_id": "B101",
              "issue_severity": "LOW", "issue_confidence": "HIGH"}]), 0),
])
def test_bad_reports_or_exit_codes_are_errors(tmp_path, source, monkeypatch, payload, code):
    _mock_bandit(monkeypatch, payload, code)
    result = run_bandit(tmp_path, ["app.py"])
    assert result["status"] == "error" and "synthetic secret" not in repr(result)


def test_missing_and_timeout_do_not_pass(tmp_path, source, monkeypatch):
    def missing(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="No module named bandit\n")
    monkeypatch.setattr("tester_agent.security.static_analysis.subprocess.run", missing)
    assert run_bandit(tmp_path, ["app.py"])["status"] == "unavailable"
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 1, output="synthetic secret")
    monkeypatch.setattr("tester_agent.security.static_analysis.subprocess.run", timeout)
    result = run_bandit(tmp_path, ["app.py"], timeout=1)
    assert result["status"] == "error" and "synthetic secret" not in repr(result)


@pytest.mark.parametrize("path", ["../outside.py", "/outside.py", "C:/outside.py", "missing.py", "app.txt"])
def test_invalid_paths_fail_closed(tmp_path, source, path):
    assert run_bandit(tmp_path, [path])["status"] == "error"


def test_symlink_escape_is_rejected(tmp_path, source):
    link = tmp_path / "link.py"
    try:
        link.symlink_to(source)
    except OSError:
        pytest.skip("symlinks unavailable")
    assert run_bandit(tmp_path, ["link.py"])["status"] == "error"


def test_out_of_scope_report_location_is_rejected(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source, filename="other.py")]), 1)
    assert run_bandit(tmp_path, ["app.py"])["status"] == "error"


def test_out_of_bounds_finding_line_is_rejected(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source, line_number=99)]), 1)
    assert run_bandit(tmp_path, ["app.py"])["status"] == "error"


def test_unknown_confidence_is_rejected(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source, issue_confidence="UNKNOWN")]), 1)
    assert run_bandit(tmp_path, ["app.py"])["status"] == "error"


def test_real_bandit_ignores_target_suppression(tmp_path, monkeypatch):
    if importlib.util.find_spec("bandit") is None:
        pytest.skip("Bandit is unavailable in the test environment")
    (tmp_path / ".bandit").write_text("[bandit]\nskips = B101\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("assert False  # nosec B101\n", encoding="utf-8")
    (tmp_path / "clean.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "unrelated.py").write_text("assert False\n", encoding="utf-8")
    (tmp_path / "bandit.cmd").write_text("@exit /b 99\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path))
    result = run_bandit(tmp_path, ["app.py", "clean.py"])
    assert result["status"] == "findings"
    assert any(f["rule"] == "B101" and f["file"] == "app.py" for f in result["findings"])
    assert all(f["file"] != "unrelated.py" for f in result["findings"])


def test_missing_requested_file_metrics_fails_closed(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, json.dumps({"results": [], "errors": [], "metrics": {"_totals": {}}}))
    assert run_bandit(tmp_path, ["app.py"])["status"] == "error"


def test_partial_file_metrics_fails_closed(tmp_path, source, monkeypatch):
    (tmp_path / "other.py").write_text("x = 1\n", encoding="utf-8")
    _mock_bandit(monkeypatch, json.dumps({"results": [], "errors": [],
                                        "metrics": {str(source): {}, "_totals": {}}}))
    assert run_bandit(tmp_path, ["app.py", "other.py"])["status"] == "error"


@pytest.mark.parametrize("filename", ["4111111111111111.py", "AKIAABCDEFGHIJKLMNOP.py", "password=syntheticSecret123.py"])
def test_sensitive_filename_is_not_returned(tmp_path, monkeypatch, filename):
    source = tmp_path / filename
    source.write_text("assert False\n", encoding="utf-8")
    report = {"results": [_issue(source)], "errors": [], "metrics": {str(source): {}, "_totals": {}}}
    _mock_bandit(monkeypatch, json.dumps(report), 1)
    result = run_bandit(tmp_path, [filename])
    assert result["status"] == "findings" and filename not in repr(result)
    assert result["findings"][0]["file"] is None


def test_wrapper_does_not_resolve_bandit_via_path(tmp_path, source, monkeypatch):
    def run(args, **kwargs):
        assert args[:3] == [sys.executable, "-I", "-m"] and args[3] == "bandit"
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps({
            "results": [], "errors": [], "metrics": {str(source): {}, "_totals": {}},
        }), stderr="")
    monkeypatch.setattr("tester_agent.security.static_analysis.subprocess.run", run)
    assert run_bandit(tmp_path, ["app.py"])["status"] == "passed"


def test_medium_bandit_finding_on_added_line_fails(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source)]), 1)
    result = classify_bandit(tmp_path, ["app.py"], {"app.py": {1}})
    assert result["status"] == "findings" and result["blocking"] is True
    assert result["findings"][0]["blocking"] is True
    assert result["findings"][0]["severity"] == "medium"


def test_bandit_finding_on_unchanged_line_does_not_block(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source)]), 1)
    result = classify_bandit(tmp_path, ["app.py"], {"app.py": set()})
    assert result["blocking"] is False and result["findings"][0]["blocking"] is False


def test_low_bandit_finding_does_not_block(tmp_path, source, monkeypatch):
    _mock_bandit(monkeypatch, _report([_issue(source, issue_severity="LOW")]), 1)
    result = classify_bandit(tmp_path, ["app.py"], {"app.py": {1}})
    assert result["blocking"] is False and result["findings"][0]["severity"] == "low"


@pytest.mark.parametrize("added, expected", [({1}, True), (set(), False)])
def test_high_finding_preserves_severity_and_added_line_classification(tmp_path, source, monkeypatch, added, expected):
    _mock_bandit(monkeypatch, _report([_issue(source, issue_severity="HIGH")]), 1)
    result = classify_bandit(tmp_path, ["app.py"], {"app.py": added})
    assert result["blocking"] is expected
    assert result["findings"][0]["severity"] == "high"
    assert result["findings"][0]["confidence"] == "high"
    assert result["findings"][0]["rule"] == "B101"


def test_mixed_findings_across_files(tmp_path, source, monkeypatch):
    second = tmp_path / "other.py"
    second.write_text("x = 1\n", encoding="utf-8")
    _mock_bandit(monkeypatch, _report([_issue(source), _issue(second, issue_severity="LOW")]), 1)
    result = classify_bandit(tmp_path, ["app.py", "other.py"], {"app.py": {1}, "other.py": {1}})
    assert result["blocking"] is True
    assert [f["blocking"] for f in result["findings"]] == [True, False]


@pytest.mark.parametrize("added", [None, {}, {"other.py": {1}}, {"app.py": None},
                                   {"app.py": {0}}, {"app.py": {2}}, {"app.py": {True}},
                                   {"app.py": "1"}, {"app.py": set(), "extra.py": set()}])
def test_invalid_or_missing_diff_information_is_error(tmp_path, source, monkeypatch, added):
    _mock_bandit(monkeypatch, _report([_issue(source)]), 1)
    result = classify_bandit(tmp_path, ["app.py"], added)
    assert result["status"] == "error" and not result["findings"]


def test_sensitive_filename_is_classified_before_redaction(tmp_path, monkeypatch):
    filename = "4111111111111111.py"
    source = tmp_path / filename
    source.write_text("assert False\n", encoding="utf-8")
    _mock_bandit(monkeypatch, _report([_issue(source, issue_severity="HIGH")]), 1)
    result = classify_bandit(tmp_path, [filename], {filename: {1}})
    assert result["blocking"] is True and result["findings"][0]["blocking"] is True
    assert result["findings"][0]["file"] is None and filename not in repr(result)


def test_classification_preserves_non_scan_states(tmp_path, source, monkeypatch):
    assert classify_bandit(tmp_path, [], {})["status"] == "not_applicable"
    def missing(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="No module named bandit\n")
    monkeypatch.setattr("tester_agent.security.static_analysis.subprocess.run", missing)
    assert classify_bandit(tmp_path, ["app.py"], {"app.py": set()})["status"] == "unavailable"
    _mock_bandit(monkeypatch, "malformed report", 0)
    assert classify_bandit(tmp_path, ["app.py"], {"app.py": set()})["status"] == "error"


# --- Pinned by mutation testing (cosmic-ray run on PR #18: each check below had no test of its own) ---

def _mock_raw(monkeypatch, *, code=0, stdout="", stderr="", seen=None):
    """Return Bandit's raw output exactly as given (no metrics added), recording the call."""
    def run(args, **kwargs):
        if seen is not None:
            seen.update(args=args, **kwargs)
        return subprocess.CompletedProcess(args, code, stdout=stdout, stderr=stderr)
    monkeypatch.setattr("tester_agent.security.static_analysis.subprocess.run", run)


def _full_report(source, results=(), metrics=None, errors=()):
    metrics = {str(source): {}, "_totals": {}} if metrics is None else metrics
    return json.dumps({"results": list(results), "errors": list(errors), "metrics": metrics})


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), True, "30"])
def test_invalid_timeouts_are_rejected(tmp_path, source, timeout):
    assert run_bandit(tmp_path, ["app.py"], timeout=timeout) == {
        "status": "error", "findings": [], "error": "invalid_timeout"}


def test_short_positive_timeout_is_accepted(tmp_path, source, monkeypatch):
    _mock_raw(monkeypatch, stdout=_full_report(source))
    assert run_bandit(tmp_path, ["app.py"], timeout=0.5)["status"] == "passed"


@pytest.mark.parametrize("path", ["sub\\app.py", "./app.py", "sub//app.py", "C:app.py", "", "app.py.txt", "app", 5])
def test_each_unsafe_path_form_is_rejected_on_its_own(tmp_path, source, path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "app.py").write_text("x = 1\n", encoding="utf-8")
    assert run_bandit(tmp_path, [path]) == {"status": "error", "findings": [], "error": "invalid_path"}


@pytest.mark.parametrize("changed", ["app.py", b"app.py"])
def test_a_bare_string_is_not_a_file_list(tmp_path, source, changed):
    assert run_bandit(tmp_path, changed)["error"] == "invalid_scope"


def test_root_must_be_a_folder(tmp_path, source):
    assert run_bandit(source, ["app.py"])["error"] == "invalid_scope"


def test_missing_root_or_file_fails_closed(tmp_path, source):
    assert run_bandit(tmp_path / "absent", ["app.py"])["error"] == "bandit_execution_failed"
    assert run_bandit(tmp_path, ["absent.py"])["error"] == "bandit_execution_failed"


@pytest.mark.parametrize("added, ok", [
    ({"app.py": [1]}, True), ({"app.py": [2]}, True),   # first and last line of a 2-line file
    ({"app.py": [0]}, False), ({"app.py": [3]}, False), ({"app.py": [True]}, False), ({"app.py": ["1"]}, False),
])
def test_added_line_numbers_must_be_inside_the_file(tmp_path, source, monkeypatch, added, ok):
    source.write_text("x = 1\ny = 2\n", encoding="utf-8")
    _mock_raw(monkeypatch, stdout=_full_report(source))
    result = classify_bandit(tmp_path, ["app.py"], added)
    assert (result["status"] == "passed") is ok
    if not ok:
        assert result["error"] == "invalid_diff"


@pytest.mark.parametrize("code, stdout", [(2, ""), (1, "partial output")])
def test_only_exit_1_with_no_output_means_bandit_is_missing(tmp_path, source, monkeypatch, code, stdout):
    _mock_raw(monkeypatch, code=code, stdout=stdout, stderr="No module named bandit\n")
    assert run_bandit(tmp_path, ["app.py"])["status"] == "error"


def test_exit_code_must_agree_with_findings(tmp_path, source, monkeypatch):
    finding = _issue(source, issue_severity="LOW")
    _mock_raw(monkeypatch, code=0, stdout=_full_report(source, [finding]))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "inconsistent_result"
    _mock_raw(monkeypatch, code=1, stdout=_full_report(source))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "inconsistent_result"


@pytest.mark.parametrize("payload", [
    {"results": {}, "errors": []}, {"results": [], "errors": [{"x": 1}]}, {"results": []}, [],
])
def test_report_shape_is_checked_part_by_part(tmp_path, source, monkeypatch, payload):
    if isinstance(payload, dict):
        payload["metrics"] = {str(source): {}, "_totals": {}}
    _mock_raw(monkeypatch, stdout=json.dumps(payload))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "invalid_report"


@pytest.mark.parametrize("metrics", [[], {"_totals": []}, {"{source}": {}}, {"{source}": [], "_totals": {}}])
def test_metrics_shape_is_checked_part_by_part(tmp_path, source, monkeypatch, metrics):
    metrics = json.loads(json.dumps(metrics).replace("{source}", str(source).replace("\\", "\\\\")))
    _mock_raw(monkeypatch, stdout=_full_report(source, metrics=metrics))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "invalid_metrics"


def test_same_file_reported_twice_is_rejected(tmp_path, source, monkeypatch):
    metrics = {str(source): {}, "app.py": {}, "_totals": {}}   # absolute and relative: one file
    _mock_raw(monkeypatch, stdout=_full_report(source, metrics=metrics))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "invalid_metrics"


def test_totals_may_come_first(tmp_path, source, monkeypatch):
    _mock_raw(monkeypatch, stdout=_full_report(source, metrics={"_totals": {}, str(source): {}}))
    assert run_bandit(tmp_path, ["app.py"])["status"] == "passed"


def test_relative_paths_in_the_report_are_resolved_against_the_repo(tmp_path, source, monkeypatch):
    finding = _issue("app.py", issue_severity="LOW")
    _mock_raw(monkeypatch, code=1, stdout=_full_report(source, [finding], metrics={"app.py": {}, "_totals": {}}))
    result = run_bandit(tmp_path, ["app.py"])
    assert result["status"] == "findings" and result["findings"][0]["file"] == "app.py"


@pytest.mark.parametrize("change", [
    {"test_id": "X101"}, {"issue_severity": "CRITICAL"}, {"line_number": 0},
    {"line_number": True}, {"filename": 5},
])
def test_each_finding_field_is_checked(tmp_path, source, monkeypatch, change):
    _mock_raw(monkeypatch, code=1, stdout=_full_report(source, [_issue(source, **change)]))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "invalid_finding"


@pytest.mark.parametrize("line", [1, 2, 3])
def test_findings_on_any_real_line_are_kept(tmp_path, source, monkeypatch, line):
    source.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    _mock_raw(monkeypatch, code=1, stdout=_full_report(source, [_issue(source, line_number=line, issue_severity="LOW")]))
    assert run_bandit(tmp_path, ["app.py"])["findings"][0]["line"] == line


def test_bandit_settings_from_the_environment_are_dropped(tmp_path, source, monkeypatch):
    seen = {}
    monkeypatch.setenv("BANDIT_CONFIG", "untrusted.yaml")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("PYTHONHOME", str(tmp_path))
    monkeypatch.setenv("KEEP_ME", "1")
    _mock_raw(monkeypatch, stdout=_full_report(source), seen=seen)
    assert run_bandit(tmp_path, ["app.py"])["status"] == "passed"
    env = seen["env"]
    assert "BANDIT_CONFIG" not in env and "PYTHONPATH" not in env and "PYTHONHOME" not in env
    assert env["KEEP_ME"] == "1"


def test_interpreter_inside_the_repo_is_not_trusted(tmp_path, source, monkeypatch):
    fake = tmp_path / "python.exe"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setattr("tester_agent.security.static_analysis.sys.executable", str(fake))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "untrusted_interpreter"


def test_a_folder_named_like_a_python_file_is_rejected(tmp_path, source):
    (tmp_path / "pkg.py").mkdir()
    assert run_bandit(tmp_path, ["pkg.py"])["error"] == "invalid_path"


def test_relative_interpreter_is_not_trusted(tmp_path, source, monkeypatch):
    monkeypatch.setattr("tester_agent.security.static_analysis.sys.executable", "python")
    assert run_bandit(tmp_path, ["app.py"])["error"] == "untrusted_interpreter"


def test_missing_bandit_message_with_exit_0_is_an_error(tmp_path, source, monkeypatch):
    _mock_raw(monkeypatch, code=0, stdout="", stderr="No module named bandit\n")
    assert run_bandit(tmp_path, ["app.py"])["status"] == "error"


def test_finding_one_line_past_the_end_is_rejected(tmp_path, source, monkeypatch):
    _mock_raw(monkeypatch, code=1, stdout=_full_report(source, [_issue(source, line_number=2, issue_severity="LOW")]))
    assert run_bandit(tmp_path, ["app.py"])["error"] == "invalid_finding"
