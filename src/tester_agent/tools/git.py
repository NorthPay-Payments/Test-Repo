"""Read-only git helpers for the workspace Team 4 hands over (story S2.1).

The workspace and its .git/config belong to someone else, so every call disables the
file-system monitor and hooks, ignores the user's global and system git config, and never
prompts. Nothing here writes to the repository.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess  # nosec B404
from pathlib import Path

_SAFE = ["-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}"]
_COMMIT = re.compile(r"[0-9a-f]{40}")
# The only subcommands the Tester may run (S2.2, T2.2.3): reading, never writing. There is
# no commit, merge, push, checkout, reset, apply or config: Team 4 commits, a human merges.
READ_ONLY = frozenset({"rev-parse", "diff", "show", "log", "ls-files", "cat-file", "status"})
_SHOWS_DIFFS = frozenset({"diff", "show", "log"})


class GitRefused(Exception):
    """A git subcommand the Tester may not run."""


def run_git(repo: str | Path, *args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    """Run a read-only git subcommand in ``repo``, with hooks, fsmonitor and user config off.

    The subcommand must be the first argument (no ``-c`` or ``-C`` of the caller's own), so it
    cannot be smuggled in after an option."""
    if not args or not all(isinstance(a, str) for a in args) or args[0] not in READ_ONLY:
        raise GitRefused(f"git {args[0] if args else ''} is not allowed; only {sorted(READ_ONLY)}")
    if any(a == "--output" or a.startswith("--output=") for a in args):
        raise GitRefused("--output writes a file; the Tester only reads")
    git = shutil.which("git")
    if git is None:
        raise GitRefused("git is not installed")
    # The workspace's own .git/config could name an external diff or textconv program, which
    # diff, log and show would run; these flags switch both off.
    extra = ["--no-ext-diff", "--no-textconv"] if args[0] in _SHOWS_DIFFS else []
    # A fixed argument list with a read-only subcommand, never a shell string.
    return subprocess.run(  # nosec B603
        [git, *_SAFE, args[0], *extra, *args[1:]], cwd=repo, capture_output=True, text=True, errors="replace",
        check=False, timeout=timeout, env=_env(), stdin=subprocess.DEVNULL,
    )


def _env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0"})
    return env


def head_commit(repo: str | Path) -> str | None:
    """The full commit id the workspace is on, or None if it cannot be read."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        # A fixed argument list, never a shell string.
        result = subprocess.run(  # nosec B603
            [git, *_SAFE, "rev-parse", "--verify", "HEAD^{commit}"], cwd=repo,
            capture_output=True, text=True, check=False, timeout=30, env=_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    head = (result.stdout or "").strip()
    return head if result.returncode == 0 and _COMMIT.fullmatch(head) else None
