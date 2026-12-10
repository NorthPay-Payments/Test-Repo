"""Evaluate the part of Builder dependency approval covered by the pinned contracts."""

from __future__ import annotations

import re
import sys
import sysconfig
from functools import cache
from importlib.machinery import FrozenImporter, PathFinder
from pathlib import Path, PurePosixPath

from packaging.utils import canonicalize_name

from tester_agent.guardrails.dependencies import DependencyChanges
from tester_agent.reporting import CheckRecord
from tester_agent.security.status import FINDINGS, NOT_RUN, PASSED

_PACKAGE_NAME = re.compile(r"[a-zA-Z0-9]+(?:[._-]+[a-zA-Z0-9]+)*")


def trusted_approval_names(configured: object) -> frozenset[str] | None:
    """Keep an explicit empty list distinct from missing or malformed trusted config."""
    if not isinstance(configured, list) or not all(isinstance(name, str) and _PACKAGE_NAME.fullmatch(name)
                                                  for name in configured):
        return None
    return frozenset(configured)


def _local_import(name: str, paths: set[str], *, in_tests: bool) -> bool:
    parts = name.split(".")
    module = "/".join(parts)
    if (f"{module}.py" in paths or f"{module}/__init__.py" in paths) and all(
        "/".join(parts[:i]) + "/__init__.py" in paths for i in range(1, len(parts))
    ):
        return True
    # With pytest's default import mode only a non-package tests directory gets its
    # own top-level import path. These helpers cannot certify an import in app code.
    return (in_tests and len(parts) == 1 and "tests/__init__.py" not in paths
            and f"tests/{module}.py" in paths)


def local_test_imports(paths: set[str]) -> frozenset[str]:
    """Known top-level imports for generated tests, from the verified inventory."""
    names = {PurePosixPath(path).stem for path in paths if path.endswith(".py")}
    names.update(PurePosixPath(path).parts[0] for path in paths if path.endswith("/__init__.py"))
    return frozenset(name for name in names if _local_import(name, paths, in_tests=True))


@cache
def _available_stdlib(root: str) -> bool:
    # stdlib_module_names includes modules from other platforms. Search only the
    # Tester's trusted interpreter locations, without loading the target or using cwd.
    if root not in sys.stdlib_module_names:
        return False
    if root in sys.builtin_module_names or FrozenImporter.find_spec(root) is not None:
        return True
    extension_dir = sysconfig.get_config_var("DESTSHARED") or str(Path(sys.base_exec_prefix) / "DLLs")
    spec = PathFinder.find_spec(root, [sysconfig.get_path("stdlib"), extension_dir])
    return spec is not None and spec.origin is not None


def evaluate_package_approval(evidence: DependencyChanges, approved: frozenset[str] | None) -> CheckRecord:
    paths = set(evidence.input_digests)
    external = {
        name for name in evidence.workspace_imports
        if not _available_stdlib(name.split(".", 1)[0])
        and not _local_import(name, paths, in_tests=name in evidence.test_only_imports)
    }
    directories = {path.split("/", 1)[0] for path in paths if "/" in path}
    unresolved_paths = {name for name in external if name.startswith(".") or name.split(".", 1)[0] in directories}
    new_external = external & evidence.imports
    novel = evidence.declarations - evidence.ambiguous_declarations
    denied = {name.split(".", 1)[0] for name in new_external - unresolved_paths} if approved == frozenset() else set()
    if approved is not None:
        # A manifest already names a distribution, so compare names in that namespace only.
        denied.update(novel - {canonicalize_name(name) for name in approved})
    if denied:
        names = ", ".join(sorted(denied))
        return CheckRecord("package_approval", FINDINGS, required=True,
                           detail=f"Unapproved Builder dependencies: {names}.")

    unresolved = []
    if evidence.dynamic_imports:
        unresolved.append("A dynamic import or import setting cannot be verified.")
    if evidence.ambiguous_declarations:
        unresolved.append("A changed declaration or a name declared elsewhere needs a dependency policy decision.")
    if approved is None and (external or novel):
        unresolved.append("A valid trusted approval list is required for external dependencies.")
    elif approved and external:
        unresolved.append("An external import needs a trusted distribution-to-import mapping.")
    if unresolved_paths:
        unresolved.append("A workspace path does not establish a local import target.")
    if external - new_external:
        unresolved.append("An existing import has no verified target.")
    if approved and novel:
        unresolved.append("A new declaration needs a policy decision on the Builder constraint and approval list.")
    if unresolved:
        return CheckRecord("package_approval", NOT_RUN, required=True, detail=" ".join(unresolved))

    return CheckRecord("package_approval", PASSED, required=True,
                       detail="Verified static Builder imports and supported dependency declarations.")
