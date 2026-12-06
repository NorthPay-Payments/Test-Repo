"""Detect and mask synthetic or real payment card numbers in changed lines."""

import hashlib
import json
import os
import re
import shutil
import subprocess  # nosec B404
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    rule: str
    severity: str
    masked: str


def luhn_ok(value: str) -> bool:
    """Validate a 12–19 digit card candidate, allowing spaces between digits."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?: +[0-9]+)*", value):
        return False
    digits = value.replace(" ", "")
    if not 12 <= len(digits) <= 19 or set(digits) == {"0"}:
        return False
    total = 0
    for index, char in enumerate(reversed(digits)):
        digit = int(char)
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def mask(value: str) -> str:
    """Fully mask a sensitive value, including credentials of any length."""
    return "*" * len(value)


def _mask_card(value: str) -> str:
    """Show the first and last four digits of a validated card number."""
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


_NUMBER_RUN = re.compile(r"[0-9]+(?: +[0-9]+)*")
_AWS = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
_CREDENTIAL = re.compile(
    r"\b(?:[A-Za-z][A-Za-z0-9]*[_-])*(?:api[_-]?key|password|passwd|secret|access[_-]?token)['\"]?\s*[:=]\s*"
    r"['\"](?P<value>[^'\"\r\n]+)['\"]", re.IGNORECASE,
)
_UNQUOTED = re.compile(
    r"^\s*(?:export\s+)?(?:[A-Za-z][A-Za-z0-9]*[_-])*(?:api[_-]?key|password|passwd|secret|access[_-]?token)"
    r"\s*[:=]\s*(?P<value>[A-Za-z0-9_./+\-=]{8,})\s*(?:#.*)?$", re.IGNORECASE,
)
_PRIVATE_KEY = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")


def _fixture_allowed(file: str, value: str, allowlist: set[str], text: str, repo_root: Path | None) -> bool:
    path = file.replace("\\", "/")
    parts = PurePosixPath(path).parts
    eligible = (
        value in allowlist and not path.startswith("/") and ":" not in path
        and all(part not in {".", ".."} for part in path.split("/"))
        and len(parts) >= 3 and parts[:2] == ("tests", "fixtures")
        and not any(part.lower() in {"logs", "log"} for part in parts[2:-1])
        and not parts[-1].lower().endswith((".log", ".jsonl"))
        and bool(re.fullmatch(r"\s*[A-Za-z_]\w*\s*=\s*(['\"])" + re.escape(value) + r"\1\s*", text))
    )
    if not eligible or repo_root is None:
        return False
    try:
        root = Path(repo_root).resolve(strict=True)
        current = root
        for part in parts:
            current = current / part
            if current.is_symlink():
                return False
        return current.resolve(strict=True).is_relative_to(root / "tests" / "fixtures") and current.is_file()
    except (OSError, RuntimeError):
        return False


def scan_line(file: str, line: int, text: str, allowlist: set[str], *, repo_root: Path | None = None) -> list[Finding]:
    """Find card candidates without copying the original line into findings.

    Only exact values in test-fixture paths may be allow-listed.
    """
    findings = []
    sensitive_values = []
    if (re.search(r"\b(?:print|(?:logger|logging)\.(?:debug|info|warning|error|critical|exception|log))\s*\(", text, re.IGNORECASE)
            or re.match(r"\s*(?:DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL)\b", text, re.IGNORECASE)):
        allowlist = set()
    for run in _NUMBER_RUN.finditer(text):
        parts = list(re.finditer(r"[0-9]+", run.group()))
        if len(parts) == 1:
            candidates = [(run.start(), run.end(), run.group())]
        elif all(12 <= len(part.group()) <= 19 for part in parts):
            candidates = [(run.start() + part.start(), run.start() + part.end(), part.group())
                          for part in parts]
        elif all(len(part.group()) < 12 for part in parts) and 12 <= sum(len(p.group()) for p in parts) <= 19:
            candidates = [(run.start(), run.end(), run.group().replace(" ", ""))]
        else:
            continue
        for start, end, digits in candidates:
            sensitive_values.extend((text[start:end], digits))
            before, after = text[:start], text[end:]
            if (re.search(r"[$£€]\s*$|\bUSD\s+$|[0-9]\.$", before, re.IGNORECASE)
                    or re.match(r"\.[0-9]", after)
                    or re.search(r"\bDecimal\s*\(\s*['\"]?$", before, re.IGNORECASE)):
                continue
            if luhn_ok(digits) and not _fixture_allowed(file, text[start:end], allowlist, text, repo_root):
                findings.append(Finding(file, line, "payment_card_number", "critical", _mask_card(digits)))
    for match in _AWS.finditer(text):
        value = match.group()
        sensitive_values.append(value)
        if not _fixture_allowed(file, value, allowlist, text, repo_root):
            findings.append(Finding(file, line, "aws_access_key", "critical", mask(value)))
    for match in _CREDENTIAL.finditer(text):
        value = match.group("value")
        sensitive_values.append(value)
        if not _AWS.fullmatch(value) and not _fixture_allowed(file, value, allowlist, text, repo_root):
            findings.append(Finding(file, line, "hardcoded_credential", "critical", mask(value)))
    if file.lower().endswith((".env", ".yaml", ".yml", ".ini", ".conf", ".properties")):
        match = _UNQUOTED.fullmatch(text)
        if match and re.search(r"[-+/=.]", match.group("value")):
            value = match.group("value")
            sensitive_values.append(value)
            if not _fixture_allowed(file, value, allowlist, text, repo_root):
                findings.append(Finding(file, line, "hardcoded_credential", "critical", mask(value)))
    for match in _PRIVATE_KEY.finditer(text):
        value = match.group()
        sensitive_values.append(value)
        if not _fixture_allowed(file, value, allowlist, text, repo_root):
            findings.append(Finding(file, line, "private_key", "critical", mask(value)))
    safe_file = file
    for value in sensitive_values:
        if value:
            safe_file = safe_file.replace(value, "[redacted]")
    safe_file = _AWS.sub("[redacted]", safe_file)
    for match in _NUMBER_RUN.finditer(safe_file):
        value = match.group()
        if luhn_ok(value):
            safe_file = safe_file.replace(value, "[redacted]")
    return [Finding(safe_file, f.line, f.rule, f.severity, f.masked) for f in findings]


def scan_lines(lines, allowlist, *, repo_root: Path | None = None):
    """Aggregate masked local findings from file-to-line mappings."""
    allowed = set(allowlist)
    findings = [asdict(finding) for file, numbered in lines.items()
                for line, text in numbered.items() for finding in scan_line(file, line, text, allowed, repo_root=repo_root)]
    return {"status": "failed" if findings else "passed", "scope": "changed_lines_only", "findings": findings}


def scan_git_history(repo_path: str | Path, base_commit: str) -> dict:
    """Run a redacted Gitleaks scan over base..HEAD without exposing process output."""
    executable = shutil.which("gitleaks")
    if executable is None:
        return {"status": "not_run", "findings": [], "error": "gitleaks_unavailable"}
    git_executable = shutil.which("git")
    if git_executable is None:
        return {"status": "not_run", "findings": [], "error": "git_unavailable"}
    if not isinstance(base_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", base_commit):
        return {"status": "error", "findings": [], "error": "invalid_base_commit"}
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("GIT_", "GITLEAKS_"))}
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"})
    try:
        head = subprocess.run(  # nosec B603
            [git_executable, "rev-parse", "--verify", "HEAD^{commit}"], cwd=repo_path,
            capture_output=True, text=True, check=True, timeout=30, env=env,
        ).stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{40}", head):
            raise ValueError("invalid head")
        subprocess.run(  # nosec B603
            [git_executable, "merge-base", "--is-ancestor", base_commit, head], cwd=repo_path,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=30, env=env,
        )
        with tempfile.TemporaryDirectory(prefix="tester-gitleaks-") as directory:
            work = Path(directory)
            isolated_repo = work / "history.git"
            subprocess.run(  # nosec B603
                [git_executable, "clone", "--bare", "--no-local", "--no-hardlinks", "--",
                 str(Path(repo_path).resolve()), str(isolated_repo)],
                cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=True, timeout=120, env=env,
            )
            config_file = work / "trusted.toml"
            config_file.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
            ignore_file = work / ".gitleaksignore"
            ignore_file.write_text("", encoding="utf-8")
            report_file = work / "report.json"
            result = subprocess.run([  # nosec B603
                executable, "git", "--redact=100", "--exit-code=10", "--report-format=json",
                "--config", str(config_file), "--gitleaks-ignore-path", str(ignore_file),
                "--ignore-gitleaks-allow",
                "--report-path", str(report_file),
                f"--log-opts=--full-history --diff-merges=first-parent --no-ext-diff --no-textconv --text {base_commit}..{head}",
                str(isolated_repo),
            ], cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=120, env=env)
            if result.returncode not in (0, 10):
                raise ValueError("scanner failed")
            raw = json.loads(report_file.read_text(encoding="utf-8"))
            if (not isinstance(raw, list) or (result.returncode == 10 and not raw)
                    or (result.returncode == 0 and raw)):
                raise ValueError("invalid scanner report")
            findings = []
            for item in raw:
                path, line, rule = item.get("File"), item.get("StartLine"), item.get("RuleID")
                if (not isinstance(path, str) or not isinstance(line, int) or isinstance(line, bool)
                        or line < 1 or not isinstance(rule, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", rule)):
                    raise ValueError("invalid scanner finding")
                path_id = hashlib.sha256(path.encode("utf-8")).hexdigest()
                findings.append({"file": f"sha256:{path_id}", "line": line, "rule": "gitleaks",
                                 "severity": "critical", "masked": "[redacted]"})
            return {"status": "failed" if findings else "passed", "findings": findings}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return {"status": "error", "findings": [], "error": "gitleaks_execution_failed"}
