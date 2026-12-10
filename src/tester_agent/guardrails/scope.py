"""Where the Tester may write (story S2.1, contract section 4).

Generated tests go only inside the intersection of the envelope's ``allowed_paths`` and the
test roots (``tests/``), only as new test modules (``test_*.py`` or ``*_test.py``), and never
through ``..``, absolute paths, drive letters, backslashes or symlinks. A generated-tests
patch may only add new files: it must never modify, delete or skip an existing test, because
Team 4 applies it to the branch (ADR-0007).
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath

TEST_ROOTS = ("tests/",)
_TEST_MODULE = re.compile(r"(?:test_[A-Za-z0-9_]+|[A-Za-z0-9_]+_test)\.py")


class ScopeViolation(Exception):
    """A write the Tester must not make. The message says why, without file contents."""


def _norm(path: str) -> str:
    """'tests', 'tests/' and './tests' all mean the folder 'tests/'; files keep their name."""
    path = path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def _is_dir_root(path: str) -> bool:
    return path.endswith("/") or "." not in PurePosixPath(path).name


def _under(path: str, root: str) -> bool:
    root = root.rstrip("/") + "/"
    return path == root or path.startswith(root)


def effective_write_roots(allowed_paths: list[str], test_roots=TEST_ROOTS) -> list[str]:
    """The folders or files the Tester may write: each allowed path inside a test root, or
    each test root inside an allowed folder. Empty means the task gave no test write scope."""
    roots: list[str] = []
    for raw in allowed_paths:
        allowed = _norm(raw)
        if not allowed or allowed.startswith("/") or ".." in allowed.split("/"):
            continue
        allowed_dir = allowed.rstrip("/") + "/" if _is_dir_root(allowed) else allowed
        for test_root in test_roots:
            test_root = _norm(test_root).rstrip("/") + "/"
            if _under(allowed_dir, test_root):
                candidate = allowed_dir
            elif allowed_dir.endswith("/") and _under(test_root, allowed_dir):
                candidate = test_root
            else:
                continue
            if candidate not in roots:
                roots.append(candidate)
    return roots


def check_write(repo: str | Path, rel_path: str, write_roots: list[str], *,
                extra_names: frozenset[str] = frozenset()) -> Path:
    """Return the absolute path for a new test file, or raise ScopeViolation.

    ``extra_names``: file names allowed besides test modules. Only the Tester's own files use it
    (its request helper, tests/tester_http.py), never anything the model wrote."""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ScopeViolation("empty path")
    if "\\" in rel_path:
        raise ScopeViolation(f"{rel_path!r}: use forward slashes")
    if rel_path.startswith("/") or PureWindowsPath(rel_path).drive or PureWindowsPath(rel_path).is_absolute():
        raise ScopeViolation(f"{rel_path!r}: absolute paths are outside the sandbox")
    parts = rel_path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ScopeViolation(f"{rel_path!r}: '..', '.' and empty segments are not allowed")
    if not any((root.endswith("/") and _under(rel_path, root)) or rel_path == root for root in write_roots):
        raise ScopeViolation(f"{rel_path!r} is outside the write scope {write_roots}")
    if not _TEST_MODULE.fullmatch(parts[-1]) and parts[-1] not in extra_names:
        raise ScopeViolation(f"{rel_path!r}: the Tester only writes test modules (test_*.py or *_test.py)")
    root = Path(repo).resolve()
    current = root
    for part in parts:
        current = current / part
        if current.is_symlink():
            raise ScopeViolation(f"{rel_path!r}: a symlink in the path could escape the sandbox")
    target = current.resolve()
    if not target.is_relative_to(root):
        raise ScopeViolation(f"{rel_path!r} resolves outside the sandbox")
    return target


_DIFF_HEADER = re.compile(r"^diff --git a/(?P<a>\S+) b/(?P<b>\S+)$", re.MULTILINE)


def check_new_test_patch(repo: str | Path, patch: str, write_roots: list[str], *,
                         extra_names: frozenset[str] = frozenset()) -> list[str]:
    """Check a generated_tests patch adds only new test modules in scope; return their paths.

    Every file in it must be new ("new file mode" and "--- /dev/null"), not already present,
    and pass check_write. Anything else (a modified, deleted or renamed file) is rejected."""
    headers = list(_DIFF_HEADER.finditer(patch))
    if not headers:
        raise ScopeViolation("the patch adds no files")
    added = []
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(patch)
        block = patch[header.start():end]
        path = header.group("b")
        if header.group("a") != path or "\nnew file mode " not in block or "\n--- /dev/null" not in block:
            raise ScopeViolation(f"{path!r}: the patch may only add new files, not change existing ones")
        target = check_write(repo, path, write_roots, extra_names=extra_names)
        if target.exists():
            raise ScopeViolation(f"{path!r} already exists: existing tests are never replaced")
        added.append(path)
    return added
