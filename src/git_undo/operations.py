"""Plan and apply undo / redo operations on top of git reflog."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .git import branch_exists, git, repo_root
from .reflog import read_reflog


@dataclass
class UndoPlan:
    target_selector: str
    target_sha: str
    mode: str  # "soft" | "mixed" | "hard"
    backup_branch: str
    current_sha: str
    op_being_undone: str
    subject: str


def _make_backup_branch_name() -> str:
    return f"undo/backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def _unique_backup_branch_name(cwd: Path | None = None) -> str:
    base = _make_backup_branch_name()
    if not branch_exists(base, cwd=cwd):
        return base
    # Disambiguate if a backup already exists from the same second
    i = 2
    while branch_exists(f"{base}-{i}", cwd=cwd):
        i += 1
    return f"{base}-{i}"


def choose_mode(op: str) -> str:
    """Pick a sensible reset mode for the operation we're undoing."""
    # Undoing a `commit`: keep your changes staged so you can re-commit.
    # Undoing destructive operations (reset/rebase/merge/...): restore the working tree.
    if op in {"commit", "amend"}:
        return "soft"
    return "hard"


def plan_undo(target_selector: str | None = None, cwd: Path | None = None) -> UndoPlan:
    entries = read_reflog(cwd=cwd)
    if len(entries) < 2:
        raise RuntimeError(
            "Nothing to undo: the reflog has fewer than two entries in this repository."
        )
    current = entries[0]
    if target_selector is None:
        target = entries[1]
    else:
        match = next((e for e in entries if e.selector == target_selector), None)
        if match is None:
            raise RuntimeError(f"No reflog entry matching {target_selector!r}.")
        if match.selector == current.selector:
            raise RuntimeError("The selected entry is the current HEAD; nothing to undo.")
        target = match
    return UndoPlan(
        target_selector=target.selector,
        target_sha=target.sha,
        mode=choose_mode(current.op),
        backup_branch=_unique_backup_branch_name(cwd=cwd),
        current_sha=current.sha,
        op_being_undone=current.op,
        subject=current.subject,
    )


def apply_undo(plan: UndoPlan, cwd: Path | None = None) -> None:
    # Save the current HEAD as a branch so the user can always recover.
    git("branch", plan.backup_branch, plan.current_sha, cwd=cwd)
    git("reset", f"--{plan.mode}", plan.target_sha, cwd=cwd)
    _save_last_undo(plan, cwd=cwd)


def _state_file(cwd: Path | None = None) -> Path:
    return repo_root(cwd=cwd) / ".git" / "git-undo" / "last-undo"


def _save_last_undo(plan: UndoPlan, cwd: Path | None = None) -> None:
    path = _state_file(cwd=cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join([plan.current_sha, plan.target_sha, plan.mode, plan.backup_branch]) + "\n"
    )


@dataclass
class RedoState:
    previous_sha: str  # where HEAD was before the undo
    after_undo_sha: str  # where HEAD landed after the undo
    mode: str
    backup_branch: str


def load_last_undo(cwd: Path | None = None) -> RedoState | None:
    path = _state_file(cwd=cwd)
    if not path.exists():
        return None
    lines = path.read_text().splitlines()
    if len(lines) < 4:
        return None
    return RedoState(
        previous_sha=lines[0],
        after_undo_sha=lines[1],
        mode=lines[2],
        backup_branch=lines[3],
    )


def apply_redo(cwd: Path | None = None) -> RedoState:
    state = load_last_undo(cwd=cwd)
    if state is None:
        raise RuntimeError("No previous undo to redo.")
    git("reset", f"--{state.mode}", state.previous_sha, cwd=cwd)
    # Clear state so a second `redo` doesn't repeat itself.
    _state_file(cwd=cwd).unlink(missing_ok=True)
    return state
