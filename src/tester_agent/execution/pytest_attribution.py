"""Trusted pytest launcher that records structured call-phase failure evidence."""

from __future__ import annotations

import dis
import inspect
import json
import sys
from pathlib import Path
from unittest import case as unittest_case

import pytest

_UNITTEST_CASE = Path(unittest_case.__file__).resolve()
_PYTEST_FAIL = Path(inspect.getfile(pytest.fail if inspect.isfunction(pytest.fail) else type(pytest.fail))).resolve()


class FailureEvidence:
    def __init__(self, root: Path):
        self.root = root
        self.records: dict[str, dict] = {}

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_makereport(self, item, call):
        report = yield
        if call.when == "call" and report.failed and call.excinfo is not None:
            record = self._origin(call.excinfo)
            if record is not None:
                self.records[item.nodeid] = record
        return report

    def _origin(self, excinfo) -> dict | None:
        error = excinfo.value
        # Raised while another exception was being handled: the runner trusts it only when it
        # comes from the product, since test code may hide its own crash behind it.
        chained = error.__cause__ is not None or error.__context__ is not None
        frames = [(entry.frame.code.raw.co_filename, entry.lineno + 1) for entry in excinfo.traceback]
        if not frames:
            return None
        assertion = isinstance(error, AssertionError)
        last = Path(frames[-1][0])
        helper_assertion = False
        if assertion and last == _UNITTEST_CASE:
            while frames and Path(frames[-1][0]) == _UNITTEST_CASE:
                frames.pop()
            helper_assertion = True
        elif ((isinstance(error, pytest.fail.Exception) and last == _PYTEST_FAIL)
              or (assertion and last.is_relative_to(_PYTEST_FAIL.parent))):
            # pytest.fail, or a pytest helper's own check such as pytest.raises(match=...),
            # which raises while handling the exception it caught: that chain is expected.
            while frames and Path(frames[-1][0]).is_relative_to(_PYTEST_FAIL.parent):
                frames.pop()
            helper_assertion = True
            chained = chained and not assertion
        if not frames:
            return None
        name, line = frames[-1]
        path = Path(name)
        if not path.is_absolute():
            return None
        try:
            relative = path.resolve().relative_to(self.root)
        except (OSError, RuntimeError, ValueError):
            return None
        column = _assertion_column(error) if assertion and not helper_assertion else None
        return {"file": relative.as_posix(), "line": line, "column": column, "assertion": assertion,
                "helper_assertion": helper_assertion, "chained": chained}


def _assertion_column(error: BaseException) -> int | None:
    """Identify the raise instruction so a nearby assertion cannot claim the exception."""
    trace = error.__traceback__
    if trace is None:
        return None
    while trace.tb_next is not None:
        trace = trace.tb_next
    for instruction in dis.get_instructions(trace.tb_frame.f_code):
        if instruction.offset == trace.tb_lasti and instruction.opname == "RAISE_VARARGS":
            return instruction.positions.col_offset if instruction.positions else None
    return None


if __name__ == "__main__":
    destination = Path(sys.argv[1])
    root = Path.cwd().resolve()
    evidence = FailureEvidence(root)
    # The launcher is invoked with safe-path mode. Import trusted dependencies first,
    # then reproduce python -m pytest's workspace import path for the suite.
    sys.path.insert(0, str(root))
    exit_code = pytest.main(sys.argv[2:], plugins=[evidence])
    destination.write_text(json.dumps(evidence.records), encoding="utf-8")
    sys.exit(exit_code)
