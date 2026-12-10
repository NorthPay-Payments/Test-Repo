"""Sandbox and tool runner for running tests (story S2.2, tasks T2.2.0 and T2.2.3).

Generated tests are untrusted code: S1.2's AST check is a first filter only, and four review
rounds on PR #35 each found a new route to ``os``. So generated tests only ever run here:

* in a temporary copy of the workspace (with the Builder's uncommitted patch), never in
  Team 4's folder, and without ``.git`` or any symlink (a link could point outside);
* with a scrubbed environment: no tokens, keys or proxies from the caller, and HOME and the
  temp directory pointed inside the sandbox, so ``Path.home()`` and ``tmp_path`` stay inside;
* without a shell, only commands on an allowlist, under a timeout, and nothing it started
  outlives the run;
* without network, and in its own process namespace (``unshare`` on Linux, when user
  namespaces are available).

Without isolation (macOS, Windows, Ubuntu 24.04+ with user namespaces blocked) a generated
test could reach the network, read the Tester's environment through /proc and find the real
home folder, so the sandbox fails closed: ``SandboxUnavailable``. ``allow_unisolated=True``
opts in for local development; then ``network_isolated`` is False, proxy variables point at a
closed port as a best-effort block, and the runner records the required check
``sandbox_isolation`` as not run, so the verdict is inconclusive, never a pass (#36).

If the sandbox cannot be set up, nothing runs: ``SandboxUnavailable`` is raised, and the
caller reports ``blocked_by_guardrail`` (S2.2's acceptance criteria).
"""

from __future__ import annotations

import contextlib
import functools
import os
import shutil
import signal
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
WORKSPACE_EXCLUDED_NAMES = frozenset({".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                         ".venv", "venv", "node_modules", ".tox"})
_CLOSED_PORT = "http://127.0.0.1:9"  # discard port: nothing listens there
_NO_ISOLATION = (
    "no network isolation on this machine, so generated tests do not run. On Linux, allow "
    "unprivileged user namespaces (sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0). "
    "For local development only, set sandbox.allow_unisolated: true; such a run is never a pass."
)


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
    """Run ``argv`` and kill everything it started, on a timeout and after a normal exit.

    ``subprocess.run`` kills only the direct child on a timeout; anything that child started
    (a generated test, the Builder's code, a conftest.py) would keep running, and could write
    after the sandbox is deleted. So the command gets its own process group on POSIX, and the
    whole group is killed. On Windows the tree is killed on a timeout (``taskkill /T``)."""
    start = perf_counter()
    posix = os.name == "posix"
    # A fixed argument list from the allowlist, never a shell string.
    with subprocess.Popen(  # nosec B603
        argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, errors="replace", start_new_session=posix,
    ) as proc:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(proc, posix)
            stdout, stderr = _drain(proc)
            return CommandResult(argv, None, _text(stdout), _text(stderr), perf_counter() - start, timed_out=True)
        finally:
            if posix:
                _kill_tree(proc, posix)  # leftovers of a run that ended normally
    return CommandResult(argv, proc.returncode, _text(stdout), _text(stderr), perf_counter() - start)


def _kill_tree(proc: subprocess.Popen[str], posix: bool) -> None:
    if posix:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)  # the group outlives its leader while members remain
        return
    taskkill = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "taskkill.exe"
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        # A fixed argument list naming the system's own taskkill, never a shell string.
        subprocess.run([str(taskkill), "/F", "/T", "/PID", str(proc.pid)],  # nosec B603
                       capture_output=True, check=False, timeout=30)
    proc.kill()


def _drain(proc: subprocess.Popen[str]) -> tuple[str | None, str | None]:
    """What a killed command wrote before it died (``communicate`` keeps what it already read)."""
    try:
        return proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:  # a survivor still holds the pipes open
        return None, None


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


# A new network namespace has only a loopback interface, and it starts down. Tests that serve
# HTTP on 127.0.0.1 (as Target_Repo's do) need it, so bring it up (root inside the namespace
# may), then replace this process with the real command. Nothing outside becomes reachable.
# If it cannot be brought up, the probe fails and the sandbox is not isolated (fail closed).
_LOOPBACK_UP = (
    "import fcntl, os, socket, struct, sys\n"
    "s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
    "flags = struct.unpack('16sH22x', fcntl.ioctl(s, 0x8913, struct.pack('16sH22x', b'lo', 0)))[1]\n"
    "fcntl.ioctl(s, 0x8914, struct.pack('16sH22x', b'lo', flags | 1))\n"  # SIOCSIFFLAGS, IFF_UP
    "s.close()\n"
    "os.execv(sys.argv[1], sys.argv[1:])\n"
)


@functools.cache
def _network_prefix() -> tuple[str, ...]:
    """``unshare`` argv that cuts the network, if this machine allows it; otherwise empty.

    The command also gets its own PID namespace with a fresh /proc: it cannot read the Tester's
    environment (API keys) through /proc/<pid>/environ, and when the run ends (``--kill-child``)
    every process it started dies with it."""
    unshare = shutil.which("unshare") if sys.platform.startswith("linux") else None
    if unshare is None:
        return ()
    prefix = (unshare, "--net", "--map-root-user", "--pid", "--fork", "--mount-proc", "--kill-child", "--",
              sys.executable, "-I", "-c", _LOOPBACK_UP)
    try:
        probe = subprocess.run([*prefix, sys.executable, "-c", "pass"],  # nosec B603
                               capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return ()
    return prefix if probe.returncode == 0 else ()


class Sandbox:
    """A throwaway copy of a workspace to run tests in. Use as a context manager."""

    def __init__(self, workspace: str | Path, *, allow_unisolated: bool = False):
        self.workspace = Path(workspace)
        # Only a real True opts in (config ``sandbox.allow_unisolated``), never a truthy string.
        self.allow_unisolated = allow_unisolated is True
        self._dir: Path | None = None

    # -- setup and teardown -------------------------------------------------------------------

    def __enter__(self) -> Self:
        source = self.workspace.resolve()
        if not source.is_dir():
            raise SandboxUnavailable(f"workspace is not a folder: {self.workspace}")
        if not self.network_isolated and not self.allow_unisolated:
            raise SandboxUnavailable(_NO_ISOLATION)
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

    def add_trusted_file(self, rel_path: str, content: str) -> Path:
        """Write one of the Tester's own files (never model output) into the copy. It may not
        replace a file of the workspace, and must stay inside the copy."""
        target = (self.root / rel_path).resolve()
        if self.root.resolve() not in target.parents:
            raise SandboxUnavailable(f"{rel_path!r} is outside the sandbox")
        if target.exists() or target.is_symlink():
            raise SandboxUnavailable(f"{rel_path!r} already exists in the workspace")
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
            if name in WORKSPACE_EXCLUDED_NAMES or os.path.islink(os.path.join(directory, name))}
