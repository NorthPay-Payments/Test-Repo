"""Run Bandit on explicitly selected workspace files and return sanitized findings."""

from __future__ import annotations

import json
import os
import re
import subprocess  # nosec B404
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path, PureWindowsPath

from .status import ERROR, FINDINGS, NOT_APPLICABLE, NOT_RUN, PASSED


def _error(code: str) -> dict:
    return {"status": ERROR, "findings": [], "error": code}


_SENSITIVE_PATH = re.compile(
    r"(?:\d[ -]?){12,19}|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    r"(?:password|passwd|secret|api[_-]?key|token)[=_-][A-Za-z0-9_+./=-]{4,}",
    re.IGNORECASE,
)
_UNCLASSIFIED = object()


def classify_bandit(repo_root: str | Path, changed_files, added_lines, *, timeout: float = 30) -> dict:
    """Scan and classify findings against a complete per-file added-line mapping."""
    return run_bandit(repo_root, changed_files, timeout=timeout, _added_lines=added_lines)


def run_bandit(repo_root: str | Path, changed_files, *, timeout: float = 30, _added_lines=_UNCLASSIFIED) -> dict:
    """Scan explicitly supplied Python files; never return tool output or source text."""
    try:
        root = Path(repo_root).resolve(strict=True)
        if not root.is_dir() or isinstance(changed_files, (str, bytes)):
            return _error("invalid_scope")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout < float("inf"):
            return _error("invalid_timeout")
        selected = {}
        for raw in changed_files:
            if not isinstance(raw, (str, Path)):
                return _error("invalid_path")
            text = str(raw)
            path = Path(text)
            if (not text or "\\" in text or path.is_absolute() or PureWindowsPath(text).is_absolute()
                    or PureWindowsPath(text).drive or any(p in {"", ".", ".."} for p in text.split("/"))
                    or path.suffix.lower() != ".py"):
                return _error("invalid_path")
            current = root
            for part in path.parts:
                current = current / part
                if current.is_symlink():
                    return _error("invalid_path")
            resolved = current.resolve(strict=True)
            if not resolved.is_relative_to(root) or not resolved.is_file():
                return _error("invalid_path")
            selected[resolved] = resolved.relative_to(root).as_posix()
        classification = None
        if _added_lines is not _UNCLASSIFIED:
            if not isinstance(_added_lines, Mapping) or set(_added_lines) != set(selected.values()):
                return _error("invalid_diff")
            classification = {}
            for path, relative in selected.items():
                numbers = _added_lines[relative]
                if not isinstance(numbers, (set, frozenset, list, tuple)):
                    return _error("invalid_diff")
                with path.open("rb") as source:
                    line_count = sum(1 for _ in source)
                if any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= line_count for n in numbers):
                    return _error("invalid_diff")
                classification[relative] = set(numbers)
        if not selected:
            return {"status": NOT_APPLICABLE, "findings": []}
        executable = Path(sys.executable)
        if not executable.is_absolute() or executable.is_relative_to(root) or executable.resolve().is_relative_to(root):
            return _error("untrusted_interpreter")
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith("BANDIT_") and key.upper() not in {"PYTHONPATH", "PYTHONHOME"}}
        with tempfile.TemporaryDirectory(prefix="tester-bandit-") as directory:
            ini = Path(directory) / "trusted.ini"
            ini.write_text("[bandit]\n", encoding="utf-8")
            result = subprocess.run(  # nosec B603
                [str(executable), "-I", "-m", "bandit", "--format", "json", "--ignore-nosec", "--ini", str(ini), "--",
                 *(str(path) for path in selected)],
                cwd=directory, capture_output=True, text=True, check=False, timeout=timeout, env=env,
            )
        if result.returncode == 1 and not result.stdout.strip() and re.search(
            r"(?:^|\n)(?:[^\n]*: )?No module named bandit\s*$", result.stderr
        ):
            return {"status": NOT_RUN, "findings": [], "error": "bandit_unavailable"}
        report = json.loads(result.stdout)
        if (result.returncode not in (0, 1) or not isinstance(report, dict)
                or not isinstance(report.get("results"), list) or report.get("errors") != []):
            return _error("invalid_report")
        items = report["results"]
        if (result.returncode == 0) != (len(items) == 0):
            return _error("inconsistent_result")
        metrics = report.get("metrics")
        if not isinstance(metrics, dict) or not isinstance(metrics.get("_totals"), dict):
            return _error("invalid_metrics")
        reported_files = set()
        for name, data in metrics.items():
            if name == "_totals":
                continue
            if not isinstance(name, str) or not isinstance(data, dict):
                return _error("invalid_metrics")
            path = Path(name)
            resolved = (path if path.is_absolute() else root / path).resolve(strict=True)
            if resolved not in selected or resolved in reported_files:
                return _error("invalid_metrics")
            reported_files.add(resolved)
        if reported_files != set(selected):
            return _error("incomplete_scan")
        findings = []
        for item in items:
            if not isinstance(item, dict):
                return _error("invalid_report")
            rule, severity, confidence = item.get("test_id"), item.get("issue_severity"), item.get("issue_confidence")
            filename, line = item.get("filename"), item.get("line_number")
            if (not isinstance(rule, str) or not re.fullmatch(r"B[0-9]{3}", rule)
                    or severity not in {"LOW", "MEDIUM", "HIGH"} or confidence not in {"LOW", "MEDIUM", "HIGH"}
                    or not isinstance(filename, str) or not isinstance(line, int) or isinstance(line, bool) or line < 1):
                return _error("invalid_finding")
            reported = Path(filename)
            resolved = (reported if reported.is_absolute() else root / reported).resolve(strict=True)
            if resolved not in selected:
                return _error("invalid_finding")
            with resolved.open("rb") as source:
                if line > sum(1 for _ in source):
                    return _error("invalid_finding")
            relative = selected[resolved]
            finding = {"rule": rule, "severity": severity.lower(), "confidence": confidence.lower(),
                       "file": None if _SENSITIVE_PATH.search(relative) else relative, "line": line}
            if classification is not None:
                finding["blocking"] = severity in {"MEDIUM", "HIGH"} and line in classification[relative]
            findings.append(finding)
        output = {"status": FINDINGS if findings else PASSED, "findings": findings}
        if classification is not None:
            output["blocking"] = any(finding["blocking"] for finding in findings)
        return output
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        return _error("bandit_execution_failed")
