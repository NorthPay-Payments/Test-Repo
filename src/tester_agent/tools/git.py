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
