from __future__ import annotations

from pathlib import Path

from git_undo.reflog import classify, read_reflog
from tests.conftest import commit_file


def test_classify_known_ops():
    assert classify("commit: add feature") == "commit"
    assert classify("commit (amend): tweak") == "amend"
    assert classify("reset: moving to HEAD~1") == "reset"
    assert classify("rebase -i (start): checkout main") == "rebase"
    assert classify("merge feature: Merge made by recursive.") == "merge"
    assert classify("cherry-pick: pick abc") == "cherry-pick"
    assert classify("checkout: moving from main to feature") == "checkout"
    assert classify("pull: Fast-forward") == "pull"


def test_classify_unknown():
    assert classify("") == "unknown"
    assert classify("weird op: nothing") == "weird op"


def test_read_reflog_returns_entries(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    commit_file(git_repo, "b.txt", "two", "add b")
    entries = read_reflog()
    # Two commits + initial = 3 entries
    assert len(entries) >= 3
    # Newest first
    assert entries[0].selector == "HEAD@{0}"
    assert entries[0].op == "commit"
    assert "add b" in entries[0].subject
    assert entries[1].selector == "HEAD@{1}"
