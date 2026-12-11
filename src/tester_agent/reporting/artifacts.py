"""Report artifacts (story S2.3, task T2.3.3; contract section 4, ADR-0007).

The Tester writes its detail under ``<artifacts_dir>/<run_id>/<task_id>/`` and returns each
file as a contract artifact whose ``uri`` is relative to ``artifacts_dir``:

* ``test_report.json`` (``test_report``): every test, the verdict and its reasons, and a
  command that reproduces each failing or flaky test;
* ``defects.json`` (``defect_list``): the contract defects, which are also what the Builder
  receives, and the flaky and errored tests kept apart from them;
* ``coverage.json`` (``coverage_report``): changed-line coverage, when it was measured;
* ``generated_tests.patch`` (``generated_tests``): after a pass only, the generated tests as a
  git-format diff that only adds new files, which Team 4 applies and commits on the feature
  branch after its own scope and secret checks (ADR-0007).

A succeeded result must carry ``test_report`` and ``defect_list`` (contract section 4).
"""

from __future__ import annotations

import json
import shlex
from collections.abc import Mapping, Sequence
from pathlib import Path

from .report import CheckRecord, DefectList, to_contract_defect

REPORT_VERSION = 1


def reproduction_command(nodeid: str) -> str:
    """The command that runs one test again from the repository root."""
    return f"python -m pytest {shlex.quote(nodeid)}"


def _task_folder(artifacts_dir: str | Path, run_id: str, task_id: str) -> Path:
    root = Path(artifacts_dir).resolve()
    folder = (root / run_id / task_id).resolve()
    # The ids come from the envelope: they must not lead outside artifacts_dir.
    if folder.parent.parent != root or not run_id or not task_id:
        raise ValueError(f"run_id and task_id must be single folder names, got {run_id!r} and {task_id!r}")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def new_files_patch(files: Mapping[str, str]) -> str:
    """A git-format diff that adds each file (path -> content), for ``git apply``.

    Lines end at "\n" only, as git counts them; a last line without one gets git's
    "\\ No newline at end of file" marker, so the file is applied byte for byte."""
    out = []
    for path in sorted(files):
        content = files[path]
        if not content:
            raise ValueError(f"{path}: an empty file has no lines to add")
        parts = content.split("\n")
        lines = [part + "\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
        out += [f"diff --git a/{path} b/{path}\n", "new file mode 100644\n", "--- /dev/null\n",
                f"+++ b/{path}\n", f"@@ -0,0 +1,{len(lines)} @@\n"]
        out += ["+" + line for line in lines]
        if not content.endswith("\n"):
            out.append("\n\\ No newline at end of file\n")
    return "".join(out)


def write_generated_tests(artifacts_dir: str | Path, run_id: str, task_id: str, patch: str) -> dict:
    """Write the generated_tests patch next to the reports and return its contract artifact."""
    folder = _task_folder(artifacts_dir, run_id, task_id)
    # newline="": the patch is written exactly, so "\r\n" in a file stays as it is.
    with (folder / "generated_tests.patch").open("w", encoding="utf-8", newline="") as f:
        f.write(patch)
    return {"type": "generated_tests", "uri": f"{run_id}/{task_id}/generated_tests.patch"}


def write_reports(artifacts_dir: str | Path, run_id: str, task_id: str, *, run, found: DefectList,
                  verdict: str, reasons: Sequence[str], coverage: Mapping | None = None,
                  checks: Sequence[CheckRecord] = ()) -> list[dict]:
    """Write the report files and return them as contract artifacts, ``test_report`` first.

    ``run`` is S2.2's ``PytestRun`` (None when the tests did not run). ``coverage``, when given,
    is written as ``coverage.json``; leave it out when nothing was measured, so no file claims a
    number that does not exist. ``checks`` are listed in the test report with their status, so a
    check that did not run is named there too."""
    folder = _task_folder(artifacts_dir, run_id, task_id)
    cases = run.cases if run is not None else []
    tests = []
    for case in cases:
        entry = {"nodeid": case.nodeid, "outcome": case.outcome, "file": case.file, "line": case.line,
                 "reruns": list(case.reruns)}
        if case.outcome in {"failed", "error", "flaky"}:
            entry["message"] = case.message
            entry["reproduce"] = reproduction_command(case.nodeid)
        if case.attribution is not None:
            entry["failure_attribution"] = case.attribution
            entry["rerun_attributions"] = case.rerun_attributions
        tests.append(entry)
    counts: dict[str, int] = {}
    for case in cases:
        counts[case.outcome] = counts.get(case.outcome, 0) + 1

    files = {
        "test_report": ("test_report.json", {
            "report_version": REPORT_VERSION, "verdict": verdict, "reasons": list(reasons),
            "tests_run": len(cases), "counts": dict(sorted(counts.items())), "tests": tests,
            "checks": [{"name": c.name, "status": c.status, "required": c.required, "detail": c.detail}
                       for c in checks],
        }),
        "defect_list": ("defects.json", {
            "report_version": REPORT_VERSION, "defects": [to_contract_defect(f) for f in found.defects],
            "flaky": list(found.flaky), "flaky_criteria": dict(found.flaky_criteria),
            "errored": list(found.errored),
        }),
    }
    if coverage is not None:
        files["coverage_report"] = ("coverage.json", {"report_version": REPORT_VERSION, **coverage})

    artifacts = []
    for kind, (name, body) in files.items():
        (folder / name).write_text(json.dumps(body, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        artifacts.append({"type": kind, "uri": f"{run_id}/{task_id}/{name}"})
    return artifacts
