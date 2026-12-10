import pytest

from tester_agent.execution import (
    changed_line_coverage,
    changed_source_lines,
    parse_junit,
    parse_unified_diff,
)

DIFF = """\
diff --git a/src/northpay/refunds.py b/src/northpay/refunds.py
new file mode 100644
--- /dev/null
+++ b/src/northpay/refunds.py
@@ -0,0 +1,5 @@
+from decimal import Decimal
+
+# comment
+def f(x):
+    return x
diff --git a/src/northpay/payments.py b/src/northpay/payments.py
--- a/src/northpay/payments.py
+++ b/src/northpay/payments.py
@@ -3,3 +3,4 @@ x
 a = 1
-b = 2
+b = 3
+c = 4
 d = 5
diff --git a/tests/test_refunds.py b/tests/test_refunds.py
--- /dev/null
+++ b/tests/test_refunds.py
@@ -0,0 +1 @@
+def test_x(): pass
"""


def test_diff_added_line_numbers():
    changes = parse_unified_diff(DIFF)
    assert sorted(changes["src/northpay/refunds.py"].added_lines) == [1, 2, 3, 4, 5]
    assert sorted(changes["src/northpay/payments.py"].added_lines) == [4, 5]


def test_changed_source_lines_skip_tests_blank_and_comments():
    changed = changed_source_lines(parse_unified_diff(DIFF), ["src/"])
    assert changed == {"src/northpay/refunds.py": {1, 4, 5}, "src/northpay/payments.py": {4, 5}}


def test_changed_line_coverage():
    coverage = {"files": {"src/northpay/refunds.py": {"executed_lines": [1, 4], "missing_lines": [5]}}}
    pct, gaps = changed_line_coverage(coverage, {"src/northpay/refunds.py": {1, 4, 5}})
    assert pct == pytest.approx(2 / 3)  # a fraction, like decide_verdict's coverage (#36)
    assert gaps == {"src/northpay/refunds.py": [5]}


def test_unimported_changed_file_counts_as_gap():
    pct, gaps = changed_line_coverage({"files": {}}, {"src/new.py": {1, 2}})
    assert pct == 0.0 and gaps == {"src/new.py": [1, 2]}


def test_no_coverage_data_means_not_measured():
    assert changed_line_coverage(None, {"src/a.py": {1}}) == (None, {})


JUNIT = """<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="4">
  <testcase classname="tests.test_a" name="test_ok" file="tests/test_a.py" line="3"/>
  <testcase classname="tests.test_a" name="test_bad" file="tests/test_a.py" line="7">
    <failure message="assert 1 == 2">trace</failure></testcase>
  <testcase classname="tests.test_a.TestRefunds" name="test_cls" file="tests/test_a.py" line="12"/>
  <testcase classname="tests.test_a" name="test_skip" file="tests/test_a.py" line="20">
    <skipped message="not today"/></testcase>
</testsuite></testsuites>"""


def test_parse_junit_outcomes_and_nodeids():
    cases = {c.nodeid: c for c in parse_junit(JUNIT)}
    assert cases["tests/test_a.py::test_ok"].outcome == "passed"
    bad = cases["tests/test_a.py::test_bad"]
    assert bad.outcome == "failed" and "assert 1 == 2" in bad.message and bad.line == 8
    assert cases["tests/test_a.py::TestRefunds::test_cls"].outcome == "passed"
    assert cases["tests/test_a.py::test_skip"].outcome == "skipped"
