"""Read-only git helpers for the workspace Team 4 hands over (story S2.1).

The workspace and its .git/config belong to someone else, so every call disables the
file-system monitor and hooks, ignores the user's global and system git config, and never
prompts. Nothing here writes to the repository: diff and status refresh a temporary copy of
``.git/index``, never the real one, and ``--no-optional-locks`` keeps every call from taking
``index.lock``. Nothing here runs a program the repository names either: external
diff and textconv programs are switched off and refused, and every clean, smudge and process
filter in the repository's config is emptied for the call.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess  # nosec B404
import tempfile
from pathlib import Path

_SAFE = ["--no-optional-locks", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}"]
_COMMIT = re.compile(r"[0-9a-f]{40}")
# The only subcommands the Tester may run (S2.2, T2.2.3): reading, never writing. There is
# no commit, merge, push, checkout, reset, apply or config: Team 4 commits, a human merges.
READ_ONLY = frozenset({"rev-parse", "diff", "show", "log", "ls-files", "ls-tree", "cat-file", "status"})
_SHOWS_DIFFS = frozenset({"diff", "show", "log"})
_REFRESHES_INDEX = frozenset({"diff", "status"})
# Options that write a file (--output) or run a program the repository names (--ext-diff,
# --textconv, cat-file --filters). git accepts any unambiguous abbreviation of a long option,
# so an abbreviation is refused as well.
_REFUSED_OPTIONS = ("output", "ext-diff", "textconv", "filters")
_FILTER_KEYS = r"^filter\..*\.(clean|smudge|process)$"


class GitRefused(Exception):
    """A git subcommand the Tester may not run."""


def run_git(repo: str | Path, *args: str, timeout: float = 60,
            encoding: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run a read-only git subcommand in ``repo``, with hooks, fsmonitor and user config off.

    The subcommand must be the first argument (no ``-c`` or ``-C`` of the caller's own), so it
    cannot be smuggled in after an option."""
    if not args or not all(isinstance(a, str) for a in args) or args[0] not in READ_ONLY:
        raise GitRefused(f"git {args[0] if args else ''} is not allowed; only {sorted(READ_ONLY)}")
    for arg in args[1:]:
        refused = _refused_option(arg)
        if refused:
            raise GitRefused(f"{arg} is not allowed: --{refused} writes a file or runs a program the "
                             "repository names; the Tester only reads")
    git = shutil.which("git")
    if git is None:
        raise GitRefused("git is not installed")
    # The workspace's own .git/config could name an external diff or textconv program, which
    # diff, log and show would run; these flags switch both off.
    extra = ["--no-ext-diff", "--no-textconv"] if args[0] in _SHOWS_DIFFS else []
    no_filters = _no_filters(git, repo, timeout)
    env = _env()
    with tempfile.TemporaryDirectory(prefix="tester-git-") as scratch:
        if args[0] in _REFRESHES_INDEX:
            env["GIT_INDEX_FILE"] = _index_copy(git, repo, timeout, Path(scratch))
        # A fixed argument list with a read-only subcommand, never a shell string.
        return subprocess.run(  # nosec B603
            [git, *_SAFE, *no_filters, args[0], *extra, *args[1:]], cwd=repo, capture_output=True,
            text=True, encoding=encoding, errors="strict" if encoding else "replace", check=False,
            timeout=timeout, env=env, stdin=subprocess.DEVNULL,
        )


def _index_copy(git: str, repo: str | Path, timeout: float, scratch: Path) -> str:
    """A copy of the repository's index for git to refresh: ``git diff`` rewrites stale
    timestamps in the index even with ``--no-optional-locks``, and that index is Team 4's."""
    # A fixed argument list, never a shell string; rev-parse only reads.
    found = subprocess.run(  # nosec B603
        [git, *_SAFE, "rev-parse", "--git-path", "index"], cwd=repo, capture_output=True, text=True,
        errors="replace", check=False, timeout=timeout, env=_env(), stdin=subprocess.DEVNULL,
    )
    if found.returncode != 0:  # outside a repository, git diff would compare any two files
        raise GitRefused(f"not a git repository: {repo}")
    index, copy = Path(repo) / found.stdout.strip(), scratch / "index"
    if index.is_file():
        # copy2 keeps the index's timestamp: git compares it with each file's to catch changes
        # made in the same second ("racy git"); a fresh timestamp would hide such a change.
        shutil.copy2(index, copy)
    return str(copy)


def _refused_option(arg: str) -> str | None:
    """The refused option ``arg`` spells or abbreviates (``--outp``, ``--ext-diff=x``), if any."""
    if not arg.startswith("--"):  # "--" itself gives an empty name, never refused
        return None
    name = arg[2:].split("=", 1)[0]
    return next((option for option in _REFUSED_OPTIONS if name and option.startswith(name)), None)


def _no_filters(git: str, repo: str | Path, timeout: float) -> list[str]:
    """``-c`` overrides that empty every clean, smudge and process filter the repository's config
    names. diff and status run a changed file's clean filter (chosen by ``.gitattributes``,
    which the Builder's patch can change) to compare it with the index."""
    # A fixed argument list, never a shell string; `git config` only reads here.
    listed = subprocess.run(  # nosec B603
        [git, *_SAFE, "config", "--null", "--name-only", "--get-regexp", _FILTER_KEYS], cwd=repo,
        capture_output=True, text=True, errors="replace", check=False, timeout=timeout, env=_env(),
        stdin=subprocess.DEVNULL,
    )
    if listed.returncode not in (0, 1):  # 1 means no filter is configured
        raise GitRefused("could not read the repository's filter settings")
    overrides = []
    for key in filter(None, listed.stdout.split("\0")):
        if "=" in key or "\n" in key:  # `-c key=value` splits at the first "="
            raise GitRefused("the repository names a filter git cannot safely switch off")
        driver = key.rsplit(".", 1)[0]
        overrides += ["-c", f"{key}=", "-c", f"{driver}.required=false"]
    return overrides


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
