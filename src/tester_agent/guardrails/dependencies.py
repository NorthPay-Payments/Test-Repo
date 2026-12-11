"""Collect static Builder dependency evidence. A successful read is not a policy verdict."""

from __future__ import annotations

import ast
import os
import re
import shlex
import stat
import subprocess  # nosec B404
import tomllib
from collections import Counter
from configparser import ConfigParser
from configparser import Error as ConfigError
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
_PYTEST_INI_SECTIONS = {"pytest.ini": "pytest", ".pytest.ini": "pytest", "tox.ini": "pytest",
                        "setup.cfg": "tool:pytest"}
_PYTEST_TOML = {"pytest.toml", ".pytest.toml"}
_OPAQUE_CONFIGS = {"setup.py", "sitecustomize.py", "usercustomize.py"}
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
    except (ConfigError, DiffError, GitRefused, OSError, subprocess.SubprocessError, SyntaxError,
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

    manifest_roles = {"pyproject", "requirements"}
    manifests = {name: role for name in sources if (role := _role(repo / name)) in manifest_roles}
    changed_inputs = set(changes)
    changed_inputs.update(change.base_path for change in changes.values() if change.base_path is not None)
    changed_data = any(_role(repo / name, historical=True) is None for name in changed_inputs)
    imports: set[str] = set()
    non_test_imports: set[str] = set()
    declarations: set[str] = set()
    ambiguous: set[str] = set()
    removed: set[str] = set()
    parsed_manifests = {}
    dynamic_imports = False
    for name, change in changes.items():
        path = Path(name)
        if WORKSPACE_EXCLUDED_NAMES.intersection(path.parts):
            continue
        role = _role(repo / path, historical=change.deleted)
        old_name = name if change.deleted else change.base_path
        old_role = _role(Path(old_name), historical=True) if old_name else None
        config_kind = _config_kind(path, role)
        old_kind = _config_kind(Path(old_name), old_role) if old_name else None
        if role is None and old_role not in manifest_roles and config_kind is None and old_kind is None:
            continue

        if not change.deleted and (change.binary or name not in sources):
            raise DependencyExtractionError("Could not read a changed dependency input")
        if not change.deleted and old_name is None and not change.added:
            continue  # a mode-only tracked file, or an empty addition
        current = "" if change.deleted else sources[name].data.decode("utf-8-sig")
        previous = _base_source(repo, base, old_name) if old_name else ""
        if _config_effects(config_kind, current) != _config_effects(old_kind, previous):
            raise UnsupportedExecutionConfiguration
        if old_role in manifest_roles and (change.deleted or old_role != role):
            removed.update(_names(_declared_requirements(old_role, previous)))
        if change.deleted:
            continue
        if role == "python":
            after_imports, after_opaque, literals = _imports(current, path)
            before_imports, before_opaque, _ = _imports(previous if old_role == role else "", Path(old_name or name))
            if old_name and Path(old_name).parent == Path("tests") and path.parent != Path("tests"):
                before_imports.clear()
            added = after_imports - before_imports
            imports.update(added)
            if path.parent != Path("tests"):
                non_test_imports.update(added)
            dynamic_imports |= bool(after_opaque - before_opaque) or _changed_loader_input(path, literals, changed_inputs)
        elif role in manifest_roles:
            if (role == "pyproject" and old_name in (None, name)
                    and _without_pytest_settings(previous) == _without_pytest_settings(current)):
                continue
            before = _declared_requirements(role, previous if old_role == role else "")
            after = parsed_manifests[name] = _declared_requirements(role, current)
            old_names, new_names = _names(before), _names(after)
            declarations.update(new_names - old_names)
            removed.update(old_names - new_names)
            ambiguous.update(_names(before ^ after) & old_names & new_names)
            if change.base_path is not None and change.base_path != name:
                # Consumers select manifests by path, even when the Git rename is R100.
                ambiguous.update(old_names & new_names)

    if declarations:
        for name, role in manifests.items():
            if name not in parsed_manifests:
                parsed_manifests[name] = _declared_requirements(role, sources[name].data.decode("utf-8-sig"))
        occurrences = Counter(name for requirements in parsed_manifests.values() for name in _names(requirements))
        ambiguous.update(name for name in declarations if name in removed or occurrences[name] > 1)
    if changed_inputs and not dynamic_imports:
        dynamic_imports = _unchanged_loader_effects(repo, sources, changes, changed_inputs, changed_data)

    verify_dependency_inputs(repo, expected)
    if head_commit(repo) != base:
        raise DependencyExtractionError("Workspace HEAD changed during dependency inspection")
    return DependencyChanges(
        imports=frozenset(imports), declarations=frozenset(declarations), input_digests=expected,
        changes=changes, ambiguous_declarations=frozenset(ambiguous),
        dynamic_imports=dynamic_imports, test_only_imports=frozenset(imports - non_test_imports),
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


def _config_kind(path: Path, role: str | None) -> str | None:
    name = path.name.lower()
    parts = path.parts[1:] if len(path.parts) > 1 and path.parts[0] == "tests" else path.parts
    if (name in _OPAQUE_CONFIGS or path.suffix.lower() in _OPAQUE_EXECUTION_SUFFIXES
            or parts[0].lower() in _RUNNER_MODULES
            or len(parts) == 1 and path.suffix.lower() == ".py" and path.stem.lower() in _RUNNER_MODULES):
        return "opaque"
    if role == "pyproject":
        return "pyproject"
    return name if name in _PYTEST_INI_SECTIONS or name in _PYTEST_TOML else None


def _without_pytest_settings(source: str) -> dict:
    data = tomllib.loads(source)
    tools = data.get("tool")
    if isinstance(tools, dict) and "pytest" in tools:
        del tools["pytest"]
        if not tools:
            del data["tool"]
    return data


def _config_effects(kind: str | None, source: str) -> tuple:
    """Compare import-affecting settings. Ordinary pytest options carry no dependency decision."""
    if kind is None or not source:
        return ()
    if kind == "opaque":
        return ("opaque", source)
    setup_dependencies = ()
    if kind in _PYTEST_INI_SECTIONS:
        config = ConfigParser(interpolation=None)
        config.read_string(source)
        section = _PYTEST_INI_SECTIONS[kind]
        options = dict(config[section]) if section in config else {}
        if kind == "setup.cfg":
            setup_dependencies = tuple((key, config.get("options", key, fallback="")) for key in (
                "setup_requires", "install_requires", "tests_require", "dependency_links",
            ) if config.has_option("options", key))
            if "options.extras_require" in config:
                setup_dependencies += (("extras_require", dict(config["options.extras_require"])),)
    else:
        data = tomllib.loads(source)
        tools = data.get("tool", {}) if kind == "pyproject" else data
        if not isinstance(tools, dict):
            raise UnsupportedExecutionConfiguration
        options = tools.get("pytest", {})
        if not isinstance(options, dict):
            raise UnsupportedExecutionConfiguration
        if kind == "pyproject" and "ini_options" in options:
            ini = options["ini_options"]
            if not isinstance(ini, dict) or ini and len(options) > 1:
                raise UnsupportedExecutionConfiguration
            options = ini or {key: value for key, value in options.items() if key != "ini_options"}

    addopts = options.get("addopts", "")
    if isinstance(addopts, str):
        try:
            addopts = shlex.split(addopts)
        except ValueError as exc:
            raise UnsupportedExecutionConfiguration from exc
    if not isinstance(addopts, list) or not all(isinstance(option, str) for option in addopts):
        raise UnsupportedExecutionConfiguration
    flags = {"-p", "-o", "-c", "--override-ini", "--import-mode", "--config-file", "--confcutdir"}
    import_args = tuple(
        (option, addopts[i + 1] if option in flags and i + 1 < len(addopts) else None)
        for i, option in enumerate(addopts)
        if option.split("=", 1)[0] in flags or option.startswith(("-p", "-o", "-c"))
    )
    settings = tuple((key, options[key]) for key in ("pythonpath", "required_plugins") if options.get(key))
    return tuple(item for item in (settings, import_args, setup_dependencies) if item)


def _changed_loader_input(path: Path, literals: set[str], changed: set[str]) -> bool:
    for literal in literals:
        reference = Path(literal)
        if not reference.is_absolute() and any(
            Path(os.path.normpath(candidate)).as_posix() in changed for candidate in (reference, path.parent / reference)
        ):
            return True
    return False


def _unchanged_loader_effects(repo: Path, sources: dict[str, _Input], changes: dict[str, FileChange],
                              changed_inputs: set[str], changed_data: bool) -> bool:
    for name in sources.keys() - changes.keys():
        path = Path(name)
        role = _role(repo / path)
        if role != "python" and not (role == "pyproject" and changed_data):
            continue
        try:
            text = sources[name].data.decode("utf-8-sig")
            if role == "python":
                _, _, literals = _imports(text, path)
                if _changed_loader_input(path, literals, changed_inputs):
                    return True
            else:
                project = tomllib.loads(text).get("project", {})
                if isinstance(project, dict) and isinstance(project.get("dynamic"), list) and (
                    "dependencies" in project["dynamic"] or "optional-dependencies" in project["dynamic"]
                ):
                    raise DependencyExtractionError("Dynamic project dependencies cannot be inspected")
        except (UnicodeError, SyntaxError, tomllib.TOMLDecodeError):
            # An opaque baseline source is outside added-import analysis.
            continue
    return False


_BUILTIN_LOADERS = {"__import__", "eval", "exec"}
_IMPORT_LOADERS = _BUILTIN_LOADERS | {"import_module", "spec_from_file_location", "module_from_spec",
                                    "SourceFileLoader", "SourcelessFileLoader", "ExtensionFileLoader",
                                    "extend_path", "run_module", "run_path", "exec_module", "load_module"}
_LOADER_MODULES = {"builtins", "importlib", "importlib.util", "importlib.machinery", "pkgutil", "runpy"}
_IMPORT_SETTINGS = {"path", "meta_path", "path_hooks"}


def _imports(source: str, path: Path) -> tuple[Counter[str], Counter[str], set[str]]:
    tree = ast.parse(source)
    nodes = list(ast.walk(tree))
    names: Counter[str] = Counter()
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
                names[target if parent else "." * node.level + (node.module or "")] += 1
                continue
            if not node.module:
                continue
            names[node.module] += 1
            if node.module in _LOADER_MODULES:
                loaders.update(alias.asname or alias.name for alias in node.names
                               if alias.name in _IMPORT_LOADERS)
            if node.module == "sys":
                loaders.update(alias.asname or alias.name for alias in node.names if alias.name in _IMPORT_SETTINGS)
    parents = {child: parent for parent in nodes for child in ast.iter_child_nodes(parent)}
    bindings: dict[str, set[ast.stmt]] = {}
    statements = set()
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            statement = _statement(node, parents)
            if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                bindings.setdefault(node.id, set()).add(statement)
        if (isinstance(node, ast.Name) and node.id in loaders | {"pytest_plugins"}
                or isinstance(node, ast.Attribute) and (
                    node.attr in _IMPORT_LOADERS
                    or node.attr in _IMPORT_SETTINGS and isinstance(node.value, ast.Name) and node.value.id in sys_names
                )):
            statements.add(_statement(node, parents))
    signatures: Counter[str] = Counter()
    literals: set[str] = set()
    for statement in statements:
        pending = [statement]
        related = set()
        while pending:
            current = pending.pop()
            if current in related:
                continue
            related.add(current)
            for node in ast.walk(current):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    pending.extend(bindings.get(node.id, ()))
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    literals.add(node.value)
        signatures["\n".join(sorted(ast.dump(item) for item in related))] += 1
    return names, signatures, literals


def _statement(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> ast.stmt:
    while not isinstance(node, ast.stmt):
        node = parents[node]
    return node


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
