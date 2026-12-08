"""Detect and mask synthetic or real payment card numbers in changed lines."""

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
_SEPARATED = re.compile(r"(?<![\w.\-])[0-9]+(?P<sep>[-.])[0-9]+(?:(?P=sep)[0-9]+)+(?![\w\-]|\.[0-9])")
# Group sizes of real card layouts: Visa/Mastercard/Discover/JCB, 19-digit Visa, Amex, Diners.
_CARD_LAYOUTS = {(4, 4, 4, 4), (4, 4, 4, 4, 3), (4, 6, 5), (4, 6, 4)}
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
    # Digit groups separated by spaces are joined only when each group is a whole card (12-19
    # digits) or every group is short (< 12) and together they make 12-19 digits. That covers
    # every standard layout: 4-4-4-4 (Visa, Mastercard, Discover, JCB), 4-6-5 (Amex), 4-6-4
    # (Diners) and unspaced numbers. Deliberately not joined: mixed long + short groups such as
    # 13 + 3, which no card uses and which would add Luhn false alarms (about 1 in 10 random
    # numbers pass). Known gap: 19-digit UnionPay written 6-13 is not detected.
    candidates = []
    for run in _NUMBER_RUN.finditer(text):
        parts = list(re.finditer(r"[0-9]+", run.group()))
        if len(parts) == 1:
            candidates.append((run.start(), run.end(), run.group()))
        elif all(12 <= len(part.group()) <= 19 for part in parts):
            candidates.extend((run.start() + part.start(), run.start() + part.end(), part.group())
                              for part in parts)
        elif all(len(part.group()) < 12 for part in parts) and 12 <= sum(len(p.group()) for p in parts) <= 19:
            candidates.append((run.start(), run.end(), run.group().replace(" ", "")))
    # Cards written with "-" or "." (4111-1111-1111-1111) count only with one separator
    # throughout and a real card layout, so dates, IP addresses, phone numbers, versions and
    # amounts such as 1.234.567 are not mistaken for cards.
    for match in _SEPARATED.finditer(text):
        groups = match.group().split(match.group("sep"))
        if tuple(len(group) for group in groups) in _CARD_LAYOUTS:
            candidates.append((match.start(), match.end(), "".join(groups)))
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


# The workspace's own .git/config is not ours: never let it start a file-system monitor or
# run hooks while we read it ("git status" and "git add" would otherwise honour both).
_NO_REPO_HOOKS = ["-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}"]
_SECRET_LIKE_SEGMENT = re.compile(r"(?=[A-Za-z0-9_+/=-]*[0-9])(?=[A-Za-z0-9_+/=-]*[A-Za-z])[A-Za-z0-9_+/=-]{16,}")


def _safe_path(path: str) -> str:
    """Show the file path so the Builder knows what to fix, but redact any part of it that
    looks like a secret (a long token mixing letters and digits, an AWS key, a card number)."""
    parts = []
    for part in path.replace("\\", "/").split("/"):
        stem = part.rsplit(".", 1)[0]
        risky = (_SECRET_LIKE_SEGMENT.search(stem) or _AWS.search(part)
                 or any(luhn_ok(run.group()) for run in _NUMBER_RUN.finditer(part)))
        parts.append("[redacted]" if risky else part)
    return "/".join(parts)


def scan_git_history(repo_path: str | Path, base_commit: str) -> dict:
    """Run a redacted Gitleaks scan over base..HEAD plus any uncommitted changes, without
    exposing process output. Team 4 hands over the Builder's patch applied but NOT committed
    (contract section 1), so those changes are snapshotted as a commit in the isolated clone
    and scanned too; the workspace and its index are never modified."""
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
            [git_executable, *_NO_REPO_HOOKS, "rev-parse", "--verify", "HEAD^{commit}"], cwd=repo_path,
            capture_output=True, text=True, check=True, timeout=30, env=env,
        ).stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{40}", head):
            raise ValueError("invalid head")
        subprocess.run(  # nosec B603
            [git_executable, *_NO_REPO_HOOKS, "merge-base", "--is-ancestor", base_commit, head], cwd=repo_path,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=30, env=env,
        )
        with tempfile.TemporaryDirectory(prefix="tester-gitleaks-") as directory:
            work = Path(directory)
            isolated_repo = work / "history.git"
            subprocess.run(  # nosec B603
                [git_executable, *_NO_REPO_HOOKS, "clone", "--bare", "--no-local", "--no-hardlinks", "--",
                 str(Path(repo_path).resolve()), str(isolated_repo)],
                cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=True, timeout=120, env=env,
            )
            scan_head = head
            # Keep only the checkout's line-ending setting from the user's git config: without it,
            # every CRLF checkout on Windows looks modified and old lines would be scanned as new.
            autocrlf = subprocess.run(  # nosec B603
                [git_executable, "config", "--get", "core.autocrlf"], cwd=repo_path,
                capture_output=True, text=True, check=False, timeout=30,
            ).stdout
            autocrlf = (autocrlf or "").strip().lower()
            eol = [*_NO_REPO_HOOKS,
                   "-c", f"core.autocrlf={autocrlf if autocrlf in {'true', 'input'} else 'false'}"]
            dirty = subprocess.run(  # nosec B603
                [git_executable, *eol, "status", "--porcelain", "--untracked-files=all"], cwd=repo_path,
                capture_output=True, text=True, check=True, timeout=30, env=env,
            ).stdout
            if dirty and dirty.strip():
                # Snapshot the working tree into the isolated clone, through a private index.
                snap_env = {**env, "GIT_DIR": str(isolated_repo),
                            "GIT_WORK_TREE": str(Path(repo_path).resolve()),
                            "GIT_INDEX_FILE": str(work / "snapshot.index")}
                def snap(*args: str) -> str:
                    return subprocess.run(  # nosec B603
                        [git_executable, *eol, *args], cwd=repo_path, capture_output=True, text=True,
                        check=True, timeout=60, env=snap_env,
                    ).stdout.strip()
                snap("read-tree", head)
                snap("add", "--all")
                tree = snap("write-tree")
                if tree != snap("rev-parse", f"{head}^{{tree}}"):  # identical content: scan HEAD
                    scan_head = snap("-c", "user.name=Tester", "-c", "user.email=tester@invalid",
                                     "commit-tree", tree, "-p", head, "-m", "uncommitted changes")
                    if not re.fullmatch(r"[0-9a-f]{40}", scan_head):
                        raise ValueError("invalid snapshot")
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
                f"--log-opts=--full-history --diff-merges=first-parent --no-ext-diff --no-textconv --text {base_commit}..{scan_head}",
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
                findings.append({"file": _safe_path(path), "line": line, "rule": "gitleaks",
                                 "severity": "critical", "masked": "[redacted]"})
            return {"status": "failed" if findings else "passed", "findings": findings}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return {"status": "error", "findings": [], "error": "gitleaks_execution_failed"}
