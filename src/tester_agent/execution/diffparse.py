"""Which lines a change added (story S2.2, task T2.2.1).

Changed-line coverage needs the line numbers the change added in each file. They come from
``git diff <base>`` in Team 4's workspace, plus every untracked file: the Builder's patch is
applied but not committed, so a new file is untracked and ``git diff`` does not show it.

The diff is read with the workspace's own git config, which could change its format, so the
parser does not trust the format to be plain:

* ``--src-prefix``/``--dst-prefix`` undo ``diff.noprefix`` and ``diff.mnemonicPrefix``;
* an empty line inside a hunk is a blank context line (``diff.suppressBlankEmpty``);
* quoted paths are unquoted (``core.quotePath``, or a name with a tab or newline);
* hunk line counts decide where a hunk ends, so an added line that starts with ``++`` (shown
  as ``+++``) or a removed one that starts with ``--`` is never read as a file header.

A diff that does not parse raises ``DiffError``: the caller reports coverage as not measured
rather than guessing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from tester_agent.tools import run_git

_HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}
_MAX_UNTRACKED_BYTES = 2_000_000  # larger new files are not source code worth measuring
_TEST_NAMES = re.compile(r"(^test_.*|.*_test|^conftest)\.py$")


class DiffError(ValueError):
    """The diff could not be read or parsed; coverage is then not measured."""


@dataclass(frozen=True)
class FileChange:
    """One file in the change. ``added`` maps each added line number (1-based, in the new
    file) to its text; a deleted or binary file adds none. ``base_path`` names the old
    side when the diff provides it, including the original path of a rename.
    Git mode headers are kept even when a file also has content changes."""

    path: str
    added: dict[int, str] = field(default_factory=dict)
    deleted: bool = False
    binary: bool = False
    base_path: str | None = None
    old_mode: str | None = None
    new_mode: str | None = None

    @property
    def added_lines(self) -> set[int]:
        return set(self.added)


def parse_unified_diff(text: str) -> dict[str, FileChange]:
    """Parse ``git diff`` output into the files it changes, keyed by their new path."""
    files: dict[str, FileChange] = {}
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    i = 0
    while i < len(lines):
        if not lines[i].startswith("diff --git "):
            raise DiffError(f"expected a 'diff --git' line, got {lines[i][:80]!r}")
        header = lines[i]
        i += 1
        old_path = new_path = None
        old_mode = new_mode = None
        deleted = binary = False
        added: dict[int, str] = {}
        while i < len(lines) and not lines[i].startswith(("diff --git ", "@@ ")):
            line = lines[i]
            if line.startswith("--- "):
                old_path = _side(line[4:], "a/")
            elif line.startswith("+++ "):
                new_path = _side(line[4:], "b/")
            elif line.startswith("rename to "):
                new_path = _unquote(line[len("rename to "):])
            elif line.startswith("rename from "):
                old_path = _unquote(line[len("rename from "):])
            elif line.startswith("old mode "):
                old_mode = line.rsplit(" ", 1)[1]
            elif line.startswith(("new mode ", "new file mode ")):
                new_mode = line.rsplit(" ", 1)[1]
            elif line.startswith("deleted file mode "):
                old_mode = line.rsplit(" ", 1)[1]
                deleted = True
            elif line.startswith("Binary files ") or line == "GIT binary patch":
                binary = True
            i += 1
        while i < len(lines) and lines[i].startswith("@@ "):
            i = _read_hunk(lines, i, added)
        # A deleted file has only an old path; a binary or mode-only change has neither.
        path = (old_path if deleted else new_path) or _path_from_header(header)
        if path is None:
            raise DiffError(f"no file name in {header[:80]!r}")
        files[path] = FileChange(path, {} if deleted else added, deleted=deleted, binary=binary,
                                 base_path=old_path if not deleted else None, old_mode=old_mode, new_mode=new_mode)
    return files


def _read_hunk(lines: list[str], i: int, added: dict[int, str]) -> int:
    match = _HUNK.match(lines[i])
    if not match:
        raise DiffError(f"bad hunk header {lines[i][:80]!r}")
    old_left = 1 if match.group(1) is None else int(match.group(1))
    number = int(match.group(2))
    new_left = 1 if match.group(3) is None else int(match.group(3))
    i += 1
    while old_left > 0 or new_left > 0:
        if i >= len(lines):
            raise DiffError("a hunk ends before its line counts are used up")
        line = lines[i]
        i += 1
        if line.startswith("\\"):  # "\ No newline at end of file"
            continue
        kind, body = (line[0], line[1:]) if line else (" ", "")
        if kind == "+" and new_left > 0:
            added[number] = body
            number += 1
            new_left -= 1
        elif kind == "-" and old_left > 0:
            old_left -= 1
        elif kind == " " and old_left > 0 and new_left > 0:
            number += 1
            old_left -= 1
            new_left -= 1
        else:
            raise DiffError(f"unexpected line in a hunk: {line[:80]!r}")
    while i < len(lines) and lines[i].startswith("\\"):
        i += 1
    return i


def _side(raw: str, prefix: str) -> str | None:
    """The path on a ``---``/``+++`` line, or None for ``/dev/null``."""
    raw = raw.split("\t", 1)[0] if not raw.startswith('"') else raw
    path = _unquote(raw)
    if path == "/dev/null":
        return None
    if not path.startswith(prefix):
        raise DiffError(f"expected the {prefix!r} prefix on {path[:80]!r}")
    return path[len(prefix):]


def _path_from_header(header: str) -> str | None:
    """The path from ``diff --git a/x b/x``, for a change with no ``---``/``+++`` lines (binary
    or mode-only). Either side may be quoted (git quotes non-ASCII names by default). Unquoted
    names may hold spaces, so they are only trusted when both sides name the same path."""
    rest = header[len("diff --git "):]
    if rest.startswith('"'):
        end = _closing_quote(rest)
        left, right = rest[:end + 1], rest[end + 2:]
    elif rest.endswith('"') and ' "' in rest:
        left, right = rest.rsplit(' "', 1)
        right = '"' + right
    else:
        half = len(rest) // 2  # "a/<p> b/<p>" is always odd: the space is the middle character
        left, right = rest[:half], rest[half + 1:]
        if left[2:] != right[2:]:
            return None
    left, right = _unquote(left), _unquote(right)
    if left.startswith("a/") and right.startswith("b/"):
        return right[2:]
    return None


def _closing_quote(text: str) -> int:
    """The index of the quote that closes the quoted name at the start of ``text``."""
    i = 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
        elif text[i] == '"':
            return i
        else:
            i += 1
    raise DiffError(f"unterminated quoted path in {text[:80]!r}")


def _unquote(raw: str) -> str:
    """Undo git's C-style quoting of a path ("a/caf\\303\\251.py")."""
    if not (len(raw) >= 2 and raw.startswith('"') and raw.endswith('"')):
        return raw
    out = bytearray()
    body, i = raw[1:-1], 0
    while i < len(body):
        char = body[i]
        if char != "\\":
            out += char.encode("utf-8")
            i += 1
        elif body[i + 1:i + 4].isdigit() and len(body[i + 1:i + 4]) == 3:
            out.append(int(body[i + 1:i + 4], 8) & 0xFF)
            i += 4
        elif i + 1 < len(body) and body[i + 1] in _ESCAPES:
            out.append(_ESCAPES[body[i + 1]])
            i += 2
        else:
            raise DiffError(f"bad escape in quoted path {raw[:80]!r}")
    return out.decode("utf-8", errors="replace")


def workspace_changes(repo: str | Path, base: str) -> dict[str, FileChange]:
    """Everything the workspace changes since ``base``: tracked files from ``git diff`` (staged
    and unstaged) and every untracked, non-ignored file as wholly added."""
    diff = run_git(repo, "diff", "--no-color", "--unified=3", "--src-prefix=a/", "--dst-prefix=b/",
                   "--find-renames", base, "--")
    if diff.returncode != 0:
        raise DiffError(f"git diff failed with code {diff.returncode}")
    changes = parse_unified_diff(diff.stdout)
    listed = run_git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    if listed.returncode != 0:
        raise DiffError(f"git ls-files failed with code {listed.returncode}")
    root = Path(repo).resolve()
    for rel in filter(None, listed.stdout.split("\0")):
        changes[rel] = _untracked(root, rel)
    return changes


def _untracked(root: Path, rel: str) -> FileChange:
    """A new file the patch added: every line counts as added. A link is not followed (it
    could point outside the workspace); a binary or very large file adds no lines."""
    path = root / rel
    if path.is_symlink() or not path.is_file() or root not in path.resolve().parents:
        return FileChange(rel, {}, binary=True)
    with path.open("rb") as stream:
        data = stream.read(_MAX_UNTRACKED_BYTES + 1)
    if len(data) > _MAX_UNTRACKED_BYTES or b"\0" in data:
        return FileChange(rel, {}, binary=True)
    text = data.decode("utf-8", errors="replace")
    return FileChange(rel, {n: line for n, line in enumerate(text.splitlines(), start=1)})


def changed_source_lines(changes: Mapping[str, FileChange],
                         source_roots: Iterable[str] | None = None) -> dict[str, set[int]]:
    """The added lines that count for coverage: in Python source files under ``source_roots``
    (all files when None), not in test files, and not blank or comment-only."""
    roots = None if source_roots is None else [PurePosixPath(r.rstrip("/")) for r in source_roots]
    result: dict[str, set[int]] = {}
    for path, change in changes.items():
        pure = PurePosixPath(path)
        if change.deleted or change.binary or pure.suffix != ".py" or _is_test(pure):
            continue
        # PurePosixPath(".") is a parent of every relative path, so the root "." takes all.
        if roots is not None and not any(root in pure.parents for root in roots):
            continue
        lines = {n for n, text in change.added.items() if text.strip() and not text.strip().startswith("#")}
        if lines:
            result[path] = lines
    return result


def _is_test(path: PurePosixPath) -> bool:
    return "tests" in path.parts[:-1] or "test" in path.parts[:-1] or bool(_TEST_NAMES.match(path.name))
