from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


def _run(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


@pytest.fixture
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Initialize an empty git repo in tmp_path and chdir into it for the test."""
    _run(tmp_path, "init", "-b", "main")
    _run(tmp_path, "config", "user.email", "test@example.com")
    _run(tmp_path, "config", "user.name", "Test User")
    _run(tmp_path, "config", "commit.gpgsign", "false")
    _run(tmp_path, "commit", "--allow-empty", "-m", "initial commit")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def commit_file(repo: Path, name: str, content: str, message: str) -> None:
    (repo / name).write_text(content)
    _run(repo, "add", name)
    _run(repo, "commit", "-m", message)
