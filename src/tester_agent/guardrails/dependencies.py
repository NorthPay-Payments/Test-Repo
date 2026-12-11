"""S0.7 (RT-3): the Builder's change may not add or import a package that is not approved.

The Tester compares each changed file with its version at ``base_commit`` and finds what the
change newly brings in:

* **imports** in Python files: top-level names newly imported by the file. The standard
  library, the project's own modules and relative imports are fine.
* **declarations** in ``requirements*.txt`` and ``pyproject.toml``: package names newly
  declared by the file.

Anything else must be on Team 4's approved list (``approved_dependencies`` in its trusted
config), or the run stops with ``blocked_by_guardrail`` / ``unapproved_dependency`` before any
model call or test run. Nothing named in the change is ever installed: the Tester only reads
the files.

Limits, on purpose: names are compared after normalising case, ``-``, ``_`` and ``.``, so an
approved package whose import name differs from its distribution name (``pyyaml`` and
``yaml``) is still blocked and goes to a person. A dynamic import (``importlib``) is not seen.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

from tester_agent.execution.diffparse import FileChange
from tester_agent.tools.git import GitRefused, run_git

_MAX_BYTES = 2_000_000  # a larger manifest or module is not read, and blocks (see _read)
_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
_IMPORT = re.compile(r"^\s*import\s+(.+)$|^\s*from\s+(\.*)([\w.]*)\s+import\b")


class UnreadableChange(Exception):
    """A changed file the check needs could not be read, so the check cannot clear it."""


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def unapproved_packages(repo: Path, base_commit: str, changes: Mapping[str, FileChange],
                        local_modules: Iterable[str], approved: Iterable[str]) -> dict[str, list[str]]:
    """Each package the change newly imports or declares that is not allowed, with the files
    that bring it in. Empty when the change is clean."""
    allowed = {normalise(name) for name in approved}
    local = set(local_modules)
    found: dict[str, tuple[str, set[str]]] = {}

    def note(name: str, path: str) -> None:
        found.setdefault(normalise(name), (name, set()))[1].add(path)

    for path, change in changes.items():
        kind = _kind(path)
        if change.deleted or kind is None:
            continue
        if change.binary:  # git shows no lines, so a hidden entry could not be seen
            raise UnreadableChange(path)
        new = _read(Path(repo) / path)
        old = _base_text(repo, base_commit, path)
        if kind == "python":
            for name in _imports(new, change) - _imports(old, None):
                top = name.split(".", 1)[0]
                if top not in sys.stdlib_module_names and top not in local and normalise(top) not in allowed:
                    note(top, path)
        else:
            for name in _declared(kind, new, change) - _declared(kind, old, None):
                if normalise(name) not in allowed:
                    note(name, path)
    return {shown: sorted(paths) for shown, paths in sorted(found.values())}


def _kind(path: str) -> str | None:
    name = PurePosixPath(path).name
    if name.endswith(".py"):
        return "python"
    if name == "pyproject.toml":
        return "pyproject"
    if re.fullmatch(r"requirements[^/]*\.txt", name):
        return "requirements"
    return None


def _read(path: Path) -> str:
    try:
        if path.is_symlink() or path.stat().st_size > _MAX_BYTES:
            raise UnreadableChange(path.name)
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as e:
        raise UnreadableChange(path.name) from e


def _base_text(repo: Path, base_commit: str, path: str) -> str:
    """The file at ``base_commit``, or "" when it did not exist there (a new file)."""
    try:
        result = run_git(repo, "show", f"{base_commit}:{path}")
    except GitRefused as e:
        raise UnreadableChange(path) from e
    return result.stdout.lstrip("\ufeff") if result.returncode == 0 else ""


def _imports(source: str, change: FileChange | None) -> set[str]:
    """Absolute module names a Python file imports. With ``change``, only on its added lines
    (a whole-file parse; added lines alone when the file does not parse)."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        lines = change.added.values() if change is not None else source.splitlines()
        return {name for line in lines for name in _line_imports(line)}
    names = set()
    for node in ast.walk(tree):
        if change is not None and getattr(node, "lineno", None) not in change.added:
            continue
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names.add(node.module)
    return names


def _line_imports(line: str) -> set[str]:
    match = _IMPORT.match(line)
    if match is None or match.group(2):  # no import, or a relative one
        return set()
    if match.group(3):
        return {match.group(3)}
    parts = (part.split(" as ")[0].strip() for part in match.group(1).split("#")[0].split(","))
    return {part for part in parts if re.fullmatch(r"[\w.]+", part)}


def _declared(kind: str, source: str, change: FileChange | None) -> set[str]:
    """Package names a manifest declares. With ``change``, a requirements file counts only
    its added lines; a pyproject is read whole (then the base's names are subtracted)."""
    if kind == "requirements":
        lines = change.added.values() if change is not None else source.splitlines()
        return {name for line in lines if (name := _requirement_name(line))}
    try:
        data = tomllib.loads(source)
    except tomllib.TOMLDecodeError:
        # Unparseable: take every quoted requirement-like string on the added lines.
        lines = change.added.values() if change is not None else ()
        return {m[1] for line in lines if (m := re.match(r'\s*"([A-Za-z0-9][\w.-]*)', line))}
    project, build = data.get("project", {}), data.get("build-system", {})
    items: list = []
    if isinstance(project, dict):
        items += _list(project.get("dependencies"))
        extras = project.get("optional-dependencies")
        for group in (extras.values() if isinstance(extras, dict) else ()):
            items += _list(group)
    if isinstance(build, dict):
        items += _list(build.get("requires"))
    groups = data.get("dependency-groups")
    for group in (groups.values() if isinstance(groups, dict) else ()):
        items += [item for item in _list(group) if isinstance(item, str)]
    return {name for item in items if isinstance(item, str) and (name := _requirement_name(item))}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _requirement_name(line: str) -> str | None:
    """The package a requirement line names. An editable or URL install names no package
    here, so it is reported by its text and blocks."""
    text = line.split(" #", 1)[0].strip()
    if not text or text.startswith("#"):
        return None
    if text.startswith(("-e", "--editable")) or "://" in text.split("@", 1)[0]:
        return text[:60]
    if text.startswith("-"):  # -r, -c, --index-url ...: options, not packages
        return None
    match = _NAME.match(text)
    return match[0] if match else text[:60]
