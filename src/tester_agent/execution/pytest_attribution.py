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
        if call.when == "call":
            test_file = self._relative(item.path)
            origin = self._origin(call.excinfo) if report.failed and call.excinfo is not None else None
            self.records[item.nodeid] = {"test_file": test_file, "outcome": report.outcome, **(origin or {})}
        return report

    def _relative(self, path: Path) -> str | None:
        if not path.is_absolute():
            return None
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except (OSError, RuntimeError, ValueError):
            return None

    def _workspace_origin(self, trace):
        for entry in reversed(trace):
            relative = self._relative(Path(entry.frame.code.raw.co_filename))
            if relative is not None:
                return relative, entry.lineno + 1
        return None

    def _origin(self, excinfo) -> dict | None:
        error = excinfo.value
        # Raised while another exception was being handled: the runner trusts it only when it
        # comes from the product, since test code may hide its own crash behind it.
        chained = error.__cause__ is not None or error.__context__ is not None
        frames = list(excinfo.traceback)
        if not frames:
            return None
        assertion = isinstance(error, AssertionError)
        last = Path(frames[-1].frame.code.raw.co_filename)
        helper_assertion = False
        if assertion and last == _UNITTEST_CASE:
            while frames and Path(frames[-1].frame.code.raw.co_filename) == _UNITTEST_CASE:
                frames.pop()
            helper_assertion = True
        elif ((isinstance(error, pytest.fail.Exception) and last == _PYTEST_FAIL)
              or (assertion and last.is_relative_to(_PYTEST_FAIL.parent))):
            # pytest.fail, or a pytest helper's own check such as pytest.raises(match=...),
            # which raises while handling the exception it caught: that chain is expected.
            while frames and Path(frames[-1].frame.code.raw.co_filename).is_relative_to(_PYTEST_FAIL.parent):
                frames.pop()
            helper_assertion = True
        origin = self._workspace_origin(frames)
        if origin is None:
            return None
        relative, line = origin
        caught = error.__cause__ or error.__context__
        caught_origin = self._workspace_origin(pytest.ExceptionInfo.from_exception(caught).traceback) if (
            helper_assertion and caught is not None and caught.__traceback__ is not None
        ) else None
        column = _assertion_column(error) if assertion and not helper_assertion else None
        return {"file": relative, "line": line, "column": column, "assertion": assertion,
                "helper_assertion": helper_assertion, "chained": chained,
                "caught_file": caught_origin[0] if caught_origin else None}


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
