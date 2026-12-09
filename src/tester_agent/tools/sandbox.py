"""Sandbox and tool runner for running tests (story S2.2, tasks T2.2.0 and T2.2.3).

Generated tests are untrusted code: S1.2's AST check is a first filter only, and four review
rounds on PR #35 each found a new route to ``os``. So generated tests only ever run here:

* in a temporary copy of the workspace (with the Builder's uncommitted patch), never in
  Team 4's folder, and without ``.git`` or any symlink (a link could point outside);
* with a scrubbed environment: no tokens, keys or proxies from the caller, and HOME and the
  temp directory pointed inside the sandbox, so ``Path.home()`` and ``tmp_path`` stay inside;
* without a shell, only commands on an allowlist, under a timeout;
* without network where the platform allows it (``unshare --net`` on Linux, when user
  namespaces are available). Elsewhere the sandbox says so (``network_isolated`` is False),
  and proxy variables point at a closed port as a best-effort block.

If the sandbox cannot be set up, nothing runs: ``SandboxUnavailable`` is raised, and the
caller reports ``blocked_by_guardrail`` (S2.2's acceptance criteria).
"""

from __future__ import annotations

import functools
import os
import shutil
import subprocess  # nosec B404
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Self

from tester_agent.guardrails.scope import check_write

# Kept from the caller's environment: what a Python process needs to start, nothing else.
_KEEP_ENV = ("PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC", "LANG", "LC_ALL")
_NOT_COPIED = frozenset({".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                         ".venv", "venv", "node_modules", ".tox"})
_CLOSED_PORT = "http://127.0.0.1:9"  # discard port: nothing listens there


class SandboxUnavailable(Exception):
    """The sandbox could not be set up, so no generated test may run."""


class CommandRefused(Exception):
    """A command that is not a list of strings, or not on the allowlist."""


@dataclass(frozen=True)
class CommandResult:
    """One finished (or timed-out) command. ``returncode`` is None when it timed out."""

    argv: list[str]
    returncode: int | None
    stdout: str
    stderr: str
    seconds: float
    timed_out: bool = False


def run_command(argv: Sequence[str], *, cwd: str | Path, env: dict[str, str], timeout: float,
                allowed: Sequence[Sequence[str]]) -> CommandResult:
    """Run ``argv`` without a shell if it starts with one of the ``allowed`` prefixes.

    ``allowed`` holds argument-list prefixes, for example ``[sys.executable, "-m", "pytest"]``,
    so a listed program cannot be swapped for another and nothing is parsed from a string."""
    return _execute(_checked(argv, timeout, allowed), cwd=cwd, env=env, timeout=timeout)


def _checked(argv: Sequence[str], timeout: float, allowed: Sequence[Sequence[str]]) -> list[str]:
    if isinstance(argv, str) or not argv or not all(isinstance(a, str) for a in argv):
        raise CommandRefused("a command must be a non-empty list of strings, never a shell string")
    argv = list(argv)
    if not any(prefix and argv[:len(prefix)] == list(prefix) for prefix in allowed):
        raise CommandRefused(f"command not on the allowlist: {argv[0]}")
    if not isinstance(timeout, (int, float)) or not timeout > 0:
        raise CommandRefused("a command needs a positive timeout")
    return argv


def _execute(argv: list[str], *, cwd: str | Path, env: dict[str, str], timeout: float) -> CommandResult:
    start = perf_counter()
    try:
        # A fixed argument list from the allowlist, never a shell string.
        done = subprocess.run(  # nosec B603
            argv, cwd=cwd, env=env, capture_output=True, text=True, errors="replace",
            timeout=timeout, check=False, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as e:
        return CommandResult(argv, None, _text(e.stdout), _text(e.stderr), perf_counter() - start, timed_out=True)
    return CommandResult(argv, done.returncode, done.stdout, done.stderr, perf_counter() - start)


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


@functools.cache
def _network_prefix() -> tuple[str, ...]:
    """``unshare`` argv that cuts the network, if this machine allows it; otherwise empty."""
    unshare = shutil.which("unshare") if sys.platform.startswith("linux") else None
    if unshare is None:
        return ()
    prefix = (unshare, "--net", "--map-root-user", "--")
    try:
        probe = subprocess.run([*prefix, sys.executable, "-c", "pass"],  # nosec B603
                               capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return ()
    return prefix if probe.returncode == 0 else ()


class Sandbox:
    """A throwaway copy of a workspace to run tests in. Use as a context manager."""

    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace)
        self._dir: Path | None = None

    # -- setup and teardown -------------------------------------------------------------------

    def __enter__(self) -> Self:
        source = self.workspace.resolve()
        if not source.is_dir():
            raise SandboxUnavailable(f"workspace is not a folder: {self.workspace}")
        try:
            self._dir = Path(tempfile.mkdtemp(prefix="tester-sandbox-")).resolve()
        except OSError as e:
            raise SandboxUnavailable(f"could not create a temporary folder: {e.__class__.__name__}") from None
        # Checked before copying: a temp folder inside the workspace would copy into itself.
        if self._dir == source or source in self._dir.parents or self._dir in source.parents:
            self._cleanup()
            raise SandboxUnavailable("the sandbox must not overlap the workspace")
        try:
            shutil.copytree(source, self.root, ignore=_skip, symlinks=False)
            self.home.mkdir()
            self.temp.mkdir()
        except (OSError, shutil.Error) as e:
            self._cleanup()
            raise SandboxUnavailable(f"could not copy the workspace: {e.__class__.__name__}") from None
        return self

    def __exit__(self, *exc) -> None:
        self._cleanup()

    def _cleanup(self) -> None:
        if self._dir is not None:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None

    # -- where things are ---------------------------------------------------------------------

    @property
    def _base(self) -> Path:
        if self._dir is None:
            raise SandboxUnavailable("the sandbox is not set up (use it in a with block)")
        return self._dir

    @property
    def root(self) -> Path:
        """The copy of the workspace; tests run here."""
        return self._base / "repo"

    @property
    def home(self) -> Path:
        return self._base / "home"

    @property
    def temp(self) -> Path:
        return self._base / "tmp"

    @property
    def network_isolated(self) -> bool:
        """True when commands run without network; False means proxies are the only block."""
        return bool(_network_prefix())

    def env(self) -> dict[str, str]:
        """The scrubbed environment: no caller secrets, HOME and temp inside the sandbox."""
        env = {key: os.environ[key] for key in _KEEP_ENV if key in os.environ}
        for key in ("HOME", "USERPROFILE"):
            env[key] = str(self.home)
        for key in ("TMP", "TEMP", "TMPDIR"):
            env[key] = str(self.temp)
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            env[key] = _CLOSED_PORT
        env.update({"NO_PROXY": "", "no_proxy": "", "PYTHONNOUSERSITE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"})
        return env

    # -- using it -----------------------------------------------------------------------------

    def add_test(self, rel_path: str, content: str, write_roots: list[str]) -> Path:
        """Write one generated test file into the copy, never into the workspace (S2.1 scope)."""
        target = check_write(self.root, rel_path, write_roots)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def run(self, argv: Sequence[str], *, timeout: float, allowed: Sequence[Sequence[str]]) -> CommandResult:
        """Run an allowlisted command in the copy, with the scrubbed environment."""
        argv = _checked(argv, timeout, allowed)  # the allowlist is checked before unshare is added
        return _execute([*_network_prefix(), *argv], cwd=self.root, env=self.env(), timeout=timeout)


def _skip(directory: str, names: list[str]) -> set[str]:
    """Leave out version-control data, caches and every symlink (a link could point outside)."""
    return {name for name in names
            if name in _NOT_COPIED or os.path.islink(os.path.join(directory, name))}
