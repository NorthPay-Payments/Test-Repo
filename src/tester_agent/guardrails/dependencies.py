"""Collect static Builder dependency evidence. A successful read is not a policy verdict."""

from __future__ import annotations

import ast
import os
import re
import stat
import subprocess  # nosec B404
import tomllib
from collections import Counter
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from hashlib import sha1, sha256
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from tester_agent.execution.diffparse import DiffError, FileChange, workspace_changes
from tester_agent.tools.git import GitRefused, head_commit, run_git
from tester_agent.tools.sandbox import WORKSPACE_EXCLUDED_NAMES

MAX_DEPENDENCY_FILE_BYTES = 2_000_000
_MAX_INPUT_BYTES = 64_000_000
_NON_DEPENDENCY_TOOLS = {"bandit", "black", "coverage", "isort", "mypy", "pytest", "ruff", "setuptools"}
_EXECUTION_CONFIGS = {"pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini",
                      "setup.cfg", "setup.py", "sitecustomize.py", "usercustomize.py"}
_OPAQUE_EXECUTION_SUFFIXES = {".pth", ".pyc", ".pyd", ".so"}
_RUNNER_MODULES = {"pytest", "_pytest", "pytest_cov", "coverage"}
_PYPROJECT = "pyproject.toml"


class DependencyExtractionError(ValueError):
    """The dependency evidence is incomplete and must not be treated as clean."""


class UnsupportedExecutionConfiguration(DependencyExtractionError):
    """An execution input has dependency effects the Tester cannot verify."""


@dataclass(frozen=True)
class _Input:
    data: bytes
    mode: int


@dataclass(frozen=True)
class _RequirementKey:
    name: str
    extras: frozenset[str]
    specifier: str
    url: str | None
    marker: str | None


_Declaration = tuple[str, _RequirementKey]


@dataclass(frozen=True)
class DependencyChanges:
    imports: frozenset[str]
    declarations: frozenset[str]
    input_digests: dict[str, str]
    changes: dict[str, FileChange]
    workspace_imports: frozenset[str]
    ambiguous_declarations: frozenset[str] = frozenset()
    dynamic_imports: bool = False
    test_only_imports: frozenset[str] = frozenset()


def _role(path: Path, *, historical: bool = False) -> str | None:
    if path.suffix == ".py":
        return "python"
    if path.name.casefold() == _PYPROJECT:
        if path.name == _PYPROJECT or historical:
            return "pyproject"
        # pytest asks for the canonical spelling. The underlying directory may
        # resolve that spelling to this file, regardless of the OS default.
        try:
            if path.samefile(path.with_name(_PYPROJECT)):
                return "pyproject"
        except FileNotFoundError:
            pass
    if path.match("requirements*.txt"):
        return "requirements"
    return None


def _read_inputs(repo: Path) -> dict[str, _Input]:
    """Read the copied workspace, including data which Python can read at runtime."""
    sources = {}
    total = 0

    def walk_error(error: OSError) -> None:
        raise error

    try:
        for root, dirs, files in os.walk(repo, onerror=walk_error):
            folder = Path(root)
            dirs[:] = [name for name in dirs if name not in WORKSPACE_EXCLUDED_NAMES]
            if any((folder / name).resolve(strict=True) != folder / name for name in dirs):
                raise DependencyExtractionError("Workspace contains an unsupported directory link")
            for name in files:
                path = folder / name
                if name in WORKSPACE_EXCLUDED_NAMES:
                    continue
                if path.is_symlink():
                    if _role(path):
                        raise DependencyExtractionError("Workspace contains a linked dependency input")
                    continue  # the sandbox also omits file symlinks
                if not path.is_file() or repo not in path.resolve().parents:
                    raise DependencyExtractionError("Workspace contains an unsafe dependency path")
                limit = _MAX_INPUT_BYTES - total
                if _role(path):
                    limit = min(MAX_DEPENDENCY_FILE_BYTES, limit)
                with path.open("rb") as stream:
                    data = stream.read(limit + 1)
                    mode = stat.S_IMODE(os.fstat(stream.fileno()).st_mode)
                if len(data) > limit:
                    raise DependencyExtractionError("Dependency inputs exceed the read limit")
                total += len(data)
                sources[path.relative_to(repo).as_posix()] = _Input(data, mode)
    except (OSError, RuntimeError) as exc:
        raise DependencyExtractionError("Could not read workspace dependency inputs") from exc
    return sources


def _digests(sources: dict[str, _Input]) -> dict[str, str]:
    return {path: f"{source.mode:o}:{sha256(source.data).hexdigest()}" for path, source in sources.items()}


def verify_dependency_inputs(repo: Path, expected: dict[str, str]) -> None:
    """Reject copied inputs that no longer match the collected evidence."""
    if _digests(_read_inputs(repo.resolve())) != expected:
        raise DependencyExtractionError("Workspace dependency inputs changed after inspection")


def _base_source(repo: Path, base: str, path: str) -> str:
    # The object is immutable. Check its size before asking Git to return its content.
    ref = f"{base}:{path}"
    size = run_git(repo, "cat-file", "-s", ref)
    if size.returncode or not size.stdout.strip().isdigit():
        raise DependencyExtractionError("Could not read base dependency input size")
    if int(size.stdout) > MAX_DEPENDENCY_FILE_BYTES:
        raise DependencyExtractionError("Base dependency input exceeds the read limit")
    result = run_git(repo, "show", ref, encoding="utf-8")
    if result.returncode:
        raise DependencyExtractionError("Could not read base dependency input")
    return result.stdout.lstrip("\ufeff")


def extract_builder_dependencies(repo: Path, base: str | None) -> DependencyChanges:
    """Compare static names per changed file against a verified base. Never run Builder code."""
    try:
        return _extract(repo.resolve(), base)
    except (DiffError, GitRefused, OSError, subprocess.SubprocessError, SyntaxError,
            UnicodeError, tomllib.TOMLDecodeError, RecursionError) as exc:
        raise DependencyExtractionError("Could not inspect Builder dependency evidence") from exc


def _extract(repo: Path, base: str | None) -> DependencyChanges:
    if not base or head_commit(repo) != base:
        raise DependencyExtractionError("Workspace HEAD does not match the trusted base commit")
    sources = _read_inputs(repo)
    expected = _digests(sources)
    ignored = run_git(repo, "ls-files", "--others", "--ignored", "--exclude-standard", "-z", encoding="utf-8")
    if ignored.returncode:
        raise DependencyExtractionError("Could not identify ignored dependency inputs")
    if sources.keys() & set(ignored.stdout.split("\0")):
        raise DependencyExtractionError("Ignored dependency inputs would reach the sandbox")

    changes = workspace_changes(repo, base)
    tracked = run_git(repo, "ls-files", "--cached", "-z", encoding="utf-8")
    if tracked.returncode or sources.keys() - changes.keys() - set(tracked.stdout.split("\0")):
        raise DependencyExtractionError("The workspace diff does not cover all dependency inputs")
    _verify_omitted_inputs(repo, base, {name: sources[name].data for name in sources.keys() - changes.keys()})

    # Configuration and loaders can use other copied files, even without a diff in the
    # configuration or loader itself.
    manifests = {}
    python = {}
    for name, source in sources.items():
        path = Path(name)
        if path.name.lower() in _EXECUTION_CONFIGS or path.suffix.lower() in _OPAQUE_EXECUTION_SUFFIXES:
            raise UnsupportedExecutionConfiguration
        import_path = path.parts[1:] if len(path.parts) > 1 and path.parts[0] == "tests" else path.parts
        if (import_path[0].lower() in _RUNNER_MODULES
                or len(import_path) == 1 and path.suffix.lower() == ".py" and path.stem.lower() in _RUNNER_MODULES):
            raise UnsupportedExecutionConfiguration
        role = _role(repo / path)
        if role in {"pyproject", "requirements"}:
            manifests[name] = _declared_requirements(role, source.data.decode("utf-8-sig"))
        elif role == "python":
            python[name] = _imports(source.data.decode("utf-8-sig"), path)

    imports: set[str] = set()
    declarations: set[str] = set()
    ambiguous: set[str] = set()
    removed: set[str] = set()
    for name, change in changes.items():
        path = Path(name)
        role = _role(repo / path, historical=change.deleted)
        if role is None or WORKSPACE_EXCLUDED_NAMES.intersection(path.parts):
            continue
        if change.deleted:
            if manifests and role != "python":
                removed.update(_names(_declared_requirements(role, _base_source(repo, base, name))))
            continue
        if change.binary or name not in sources:
            raise DependencyExtractionError("Could not read a changed dependency input")
        if not change.added and change.base_path is None:
            continue

        previous = ""
        if change.base_path is not None:
            previous_role = _role(Path(change.base_path), historical=True)
            if previous_role == role:
                previous = _base_source(repo, base, change.base_path)
            elif manifests and previous_role in {"requirements", "pyproject"}:
                removed.update(_names(_declared_requirements(previous_role, _base_source(repo, base, change.base_path))))
        if role == "python":
            after_imports, _ = python[name]
            before_imports, _ = _imports(previous, Path(change.base_path or name))
            if change.base_path and Path(change.base_path).parts[0] == "tests" and path.parts[0] != "tests":
                before_imports.clear()
            added = after_imports - before_imports
            imports.update(added)
        else:
            before = _declared_requirements(role, previous)
            after = manifests[name]
            old_names, new_names = _names(before), _names(after)
            declarations.update(new_names - old_names)
            removed.update(old_names - new_names)
            ambiguous.update(_names(before ^ after) & old_names & new_names)
            if change.base_path is not None and change.base_path != name:
                # Consumers select manifests by path, even when the Git rename is R100.
                ambiguous.update(old_names & new_names)

    occurrences = Counter(name for requirements in manifests.values() for name in _names(requirements))
    ambiguous.update(name for name in declarations if name in removed or occurrences[name] > 1)

    verify_dependency_inputs(repo, expected)
    if head_commit(repo) != base:
        raise DependencyExtractionError("Workspace HEAD changed during dependency inspection")
    workspace_imports = {target for targets, _ in python.values() for target in targets}
    imports_outside_test_root = {target for name, (targets, _) in python.items()
                                 if Path(name).parent != Path("tests") for target in targets}
    return DependencyChanges(
        imports=frozenset(imports), declarations=frozenset(declarations), input_digests=expected,
        changes=changes, workspace_imports=frozenset(workspace_imports), ambiguous_declarations=frozenset(ambiguous),
        dynamic_imports=any(dynamic for _, dynamic in python.values()),
        test_only_imports=frozenset(workspace_imports - imports_outside_test_root),
    )


def _verify_omitted_inputs(repo: Path, base: str, omitted: dict[str, bytes]) -> None:
    if not omitted:
        return
    tree = run_git(repo, "ls-tree", "-r", "-z", "--full-tree", base, encoding="utf-8")
    if tree.returncode:
        raise DependencyExtractionError("Could not verify dependency inputs omitted from the diff")
    blobs = {}
    for entry in filter(None, tree.stdout.split("\0")):
        metadata, separator, path = entry.partition("\t")
        fields = metadata.split()
        if not separator or len(fields) != 3:
            raise DependencyExtractionError("Could not parse the trusted base tree")
        mode, kind, object_id = fields
        if path in omitted and kind == "blob" and mode in {"100644", "100755"}:
            blobs[path] = object_id
    for path, data in omitted.items():
        # Git can check out CRLF from an LF blob. The supported parsers treat that
        # conversion as equivalent. The sandbox digest still checks the exact bytes.
        if blobs.get(path) not in {_blob_id(data), _blob_id(data.replace(b"\r\n", b"\n"))}:
            raise DependencyExtractionError("A changed dependency input was omitted from the Git diff")


def _blob_id(data: bytes) -> str:
    return sha1(f"blob {len(data)}\0".encode("ascii") + data, usedforsecurity=False).hexdigest()


_BUILTIN_LOADERS = {"__import__", "eval", "exec"}
_IMPORT_LOADERS = _BUILTIN_LOADERS | {"import_module", "spec_from_file_location", "module_from_spec",
                                    "SourceFileLoader", "SourcelessFileLoader", "ExtensionFileLoader",
                                    "extend_path", "run_module", "run_path", "exec_module", "load_module"}
_LOADER_MODULES = {"builtins", "importlib", "importlib.util", "importlib.machinery", "pkgutil", "runpy"}
_IMPORT_SETTINGS = {"path", "meta_path", "path_hooks"}


def _imports(source: str, path: Path) -> tuple[set[str], bool]:
    tree = ast.parse(source)
    nodes = list(ast.walk(tree))
    names: set[str] = set()
    loaders = set(_BUILTIN_LOADERS)
    sys_names = {"sys"}
    for node in nodes:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
            sys_names.update(alias.asname for alias in node.names if alias.asname and alias.name == "sys")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parent = path.parts[:-node.level]
                # An import with no containing package also has no verified target.
                target = ".".join((*parent, node.module)).rstrip(".") if node.module else ".".join(parent)
                names.add(target if parent else "." * node.level + (node.module or ""))
                continue
            if not node.module:
                continue
            names.add(node.module)
            if node.module in _LOADER_MODULES:
                loaders.update(alias.asname or alias.name for alias in node.names
                               if alias.name in _IMPORT_LOADERS)
            if node.module == "sys":
                loaders.update(alias.asname or alias.name for alias in node.names if alias.name in _IMPORT_SETTINGS)
    opaque = any(
        isinstance(node, ast.Name) and node.id in loaders | {"pytest_plugins"}
        or isinstance(node, ast.Attribute) and (
            node.attr in _IMPORT_LOADERS
            or node.attr in _IMPORT_SETTINGS and isinstance(node.value, ast.Name) and node.value.id in sys_names
        )
        for node in nodes
    )
    return names, opaque


def _names(declarations: set[_Declaration]) -> set[str]:
    return {requirement.name for _, requirement in declarations}


def _declared_requirements(role: str, source: str) -> set[_Declaration]:
    if role == "requirements":
        lines = [re.split(r"\s+#", line, maxsplit=1)[0].strip() for line in source.splitlines()]
        return {("requirements", _requirement(line)) for line in lines if line and not line.startswith("#")}

    data = tomllib.loads(source)
    if data.keys() - {"project", "build-system", "dependency-groups", "tool"}:
        raise DependencyExtractionError("Unsupported pyproject metadata table")
    project = data.get("project", {})
    build = data.get("build-system", {})
    groups = data.get("dependency-groups", {})
    tools = data.get("tool", {})
    if not all(isinstance(table, dict) for table in (project, build, groups, tools)):
        raise DependencyExtractionError("Invalid pyproject dependency table")
    if tools.keys() - _NON_DEPENDENCY_TOOLS:
        raise DependencyExtractionError("Unsupported tool-specific dependency configuration")
    if tools.get("pytest"):
        raise UnsupportedExecutionConfiguration
    setuptools = tools.get("setuptools", {})
    if not isinstance(setuptools, dict):
        raise DependencyExtractionError("Invalid setuptools configuration")
    setuptools_dynamic = setuptools.get("dynamic", {})
    if not isinstance(setuptools_dynamic, dict) or {"dependencies", "optional-dependencies"} & setuptools_dynamic.keys():
        raise DependencyExtractionError("Unsupported setuptools dynamic configuration")
    dynamic = project.get("dynamic", [])
    if not isinstance(dynamic, list) or not all(isinstance(field, str) for field in dynamic):
        raise DependencyExtractionError("Invalid pyproject dynamic metadata")
    if {"dependencies", "optional-dependencies"}.intersection(dynamic):
        raise DependencyExtractionError("Dynamic project dependencies cannot be inspected")

    extras = project.get("optional-dependencies", {})
    if not isinstance(extras, dict):
        raise DependencyExtractionError("Invalid pyproject optional dependencies")
    scopes = {"project": project.get("dependencies", []), "build": build.get("requires", []),
              **{f"extra:{name}": items for name, items in extras.items()}}
    if not all(isinstance(items, list) for items in scopes.values()):
        raise DependencyExtractionError("Invalid pyproject dependency list")
    declared = {(scope, _requirement(item)) for scope, items in scopes.items() for item in items}
    return declared | _group_dependencies(groups)


def _group_dependencies(groups: dict) -> set[_Declaration]:
    edges: dict[str, set[str]] = {}
    requirements: dict[str, set[_RequirementKey]] = {}
    for group, entries in groups.items():
        key = _group_name(group)
        if key in edges or not isinstance(entries, list):
            raise DependencyExtractionError("Invalid or duplicate dependency-group definition")
        includes = edges[key] = set()
        direct = requirements[key] = set()
        for entry in entries:
            if isinstance(entry, dict) and entry.keys() == {"include-group"}:
                includes.add(_group_name(entry["include-group"]))
            else:
                direct.add(_requirement(entry))
    if any(includes - edges.keys() for includes in edges.values()):
        raise DependencyExtractionError("Dependency-group include refers to an undefined group")
    try:
        for group in TopologicalSorter(edges).static_order():
            for included in edges[group]:
                requirements[group].update(requirements[included])
    except CycleError as exc:
        raise DependencyExtractionError("Dependency-group includes form a cycle") from exc
    return {(f"group:{group}", requirement) for group, items in requirements.items() for requirement in items}


def _group_name(name: object) -> str:
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9]+(?:[-_.]+[a-zA-Z0-9]+)*", name):
        raise DependencyExtractionError("Invalid dependency-group name")
    return canonicalize_name(name)


def _requirement(item: object) -> _RequirementKey:
    if isinstance(item, str):
        try:
            requirement = Requirement(item)
        except InvalidRequirement as exc:
            raise DependencyExtractionError("Unsupported requirement syntax") from exc
        # packaging 21.x has no value equality on Requirement. Compare its parsed
        # fields explicitly, including the source, marker, and extras.
        return _RequirementKey(
            canonicalize_name(requirement.name),
            frozenset(canonicalize_name(extra) for extra in requirement.extras),
            str(requirement.specifier),
            requirement.url,
            str(requirement.marker) if requirement.marker is not None else None,
        )
    raise DependencyExtractionError("Unsupported requirement syntax")
