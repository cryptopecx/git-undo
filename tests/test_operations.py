from __future__ import annotations

from pathlib import Path

from git_undo.git import branch_exists, current_head_sha, git
from git_undo.operations import (
    apply_redo,
    apply_undo,
    choose_mode,
    load_last_undo,
    plan_undo,
)
from git_undo.reflog import read_reflog
from tests.conftest import commit_file


def test_choose_mode():
    assert choose_mode("commit") == "soft"
    assert choose_mode("amend") == "soft"
    assert choose_mode("reset") == "hard"
    assert choose_mode("rebase") == "hard"
    assert choose_mode("merge") == "hard"
    assert choose_mode("checkout") == "hard"
    assert choose_mode("unknown-op") == "hard"


def test_plan_undo_targets_previous_entry(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    commit_file(git_repo, "b.txt", "two", "add b")
    plan = plan_undo()
    assert plan.target_selector == "HEAD@{1}"
    assert plan.op_being_undone == "commit"
    assert plan.mode == "soft"
    assert plan.backup_branch.startswith("undo/backup-")
    assert plan.current_sha == current_head_sha()


def test_plan_undo_rejects_empty_history(git_repo: Path):
    # Fresh repo with just the initial commit -> only one reflog entry
    # Drop the implicit initial reflog (it has 1 entry)
    entries = read_reflog()
    assert len(entries) == 1
    import pytest

    with pytest.raises(RuntimeError, match="fewer than two"):
        plan_undo()


def test_plan_undo_with_explicit_selector(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    commit_file(git_repo, "b.txt", "two", "add b")
    commit_file(git_repo, "c.txt", "three", "add c")
    plan = plan_undo(target_selector="HEAD@{2}")
    assert plan.target_selector == "HEAD@{2}"


def test_apply_undo_creates_backup_and_resets(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    sha_before_b = current_head_sha()
    commit_file(git_repo, "b.txt", "two", "add b")
    sha_after_b = current_head_sha()
    assert sha_before_b != sha_after_b

    plan = plan_undo()
    apply_undo(plan)

    # HEAD moved back
    assert current_head_sha() == sha_before_b
    # Backup branch points at the pre-undo HEAD
    assert branch_exists(plan.backup_branch)
    backup_sha = git("rev-parse", plan.backup_branch).strip()
    assert backup_sha == sha_after_b
    # State file recorded for redo
    state = load_last_undo()
    assert state is not None
    assert state.previous_sha == sha_after_b
    assert state.after_undo_sha == sha_before_b
    assert state.mode == "soft"


def test_undo_commit_keeps_changes_staged(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    # Mode for `commit` is soft, so a.txt should still be present after undo
    plan = plan_undo()
    apply_undo(plan)
    assert (git_repo / "a.txt").exists()
    # And staged
    status = git("status", "--porcelain")
    assert "A  a.txt" in status


def test_redo_restores_post_commit_state(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    sha_after = current_head_sha()
    plan = plan_undo()
    apply_undo(plan)
    assert current_head_sha() != sha_after

    state = apply_redo()
    assert state.previous_sha == sha_after
    assert current_head_sha() == sha_after
    # Redo state file is cleared
    assert load_last_undo() is None


def test_redo_without_undo_raises(git_repo: Path):
    import pytest

    with pytest.raises(RuntimeError, match="No previous undo"):
        apply_redo()


def test_undo_reset_uses_hard_mode(git_repo: Path):
    commit_file(git_repo, "a.txt", "one", "add a")
    sha_a = current_head_sha()
    commit_file(git_repo, "b.txt", "two", "add b")
    # Now do a destructive hard reset back to a
    git("reset", "--hard", sha_a)
    # The reflog entry we want to undo is now the reset itself
    plan = plan_undo()
    assert plan.op_being_undone == "reset"
    assert plan.mode == "hard"
    apply_undo(plan)
    # b.txt should be back
    assert (git_repo / "b.txt").exists()
