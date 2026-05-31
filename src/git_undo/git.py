"""Thin wrappers around the `git` CLI."""

from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    """Raised when an underlying `git` invocation fails."""


def git(*args: str, check: bool = True, cwd: Path | None = None) -> str:
    """Run `git <args...>` and return stdout. Raises GitError on failure when check=True."""
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    if check and result.returncode != 0:
        msg = result.stderr.strip() or result.stdout.strip() or f"git {' '.join(args)} failed"
        raise GitError(msg)
    return result.stdout


def repo_root(cwd: Path | None = None) -> Path:
    return Path(git("rev-parse", "--show-toplevel", cwd=cwd).strip())


def is_dirty(cwd: Path | None = None) -> bool:
    """True if the working tree or index has uncommitted changes."""
    return bool(git("status", "--porcelain", cwd=cwd).strip())


def current_head_sha(cwd: Path | None = None) -> str:
    return git("rev-parse", "HEAD", cwd=cwd).strip()


def branch_exists(name: str, cwd: Path | None = None) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    return result.returncode == 0
