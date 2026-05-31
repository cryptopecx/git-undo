"""Command-line interface for git-undo."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .git import GitError, is_dirty
from .operations import apply_redo, apply_undo, plan_undo
from .reflog import read_reflog


class _C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    CYAN = "\033[36m"


def _color_enabled() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("GIT_UNDO_FORCE_COLOR"):
        return True
    return sys.stdout.isatty()


def _c(text: str, code: str) -> str:
    return f"{code}{text}{_C.RESET}" if _color_enabled() else text


def _print_plan(plan) -> None:
    print(f"{_c('About to undo:', _C.BOLD)} {plan.op_being_undone}")
    print(f"  {_c('Subject:', _C.DIM)}       {plan.subject}")
    print(
        f"  {_c('Reset HEAD to:', _C.DIM)} "
        f"{_c(plan.target_selector, _C.CYAN)} ({plan.target_sha[:7]}) "
        f"using {_c('--' + plan.mode, _C.YELLOW)}"
    )
    print(
        f"  {_c('Backup branch:', _C.DIM)} "
        f"{_c(plan.backup_branch, _C.GREEN)} -> {plan.current_sha[:7]}"
    )


def _confirm(prompt: str, *, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    try:
        ans = input(f"{prompt} [y/N] ").strip().lower()
    except EOFError:
        return False
    return ans in {"y", "yes"}


def cmd_list(args: argparse.Namespace) -> int:
    entries = read_reflog(n=args.n)
    if not entries:
        print("No reflog entries.")
        return 0
    for e in entries:
        sel = _c(f"{e.selector:<10}", _C.CYAN)
        op = _c(f"{e.op:<11}", _C.YELLOW)
        sha = _c(e.short_sha, _C.DIM)
        ts = _c(e.timestamp, _C.DIM)
        print(f"{sel} {sha} {op} {ts}  {e.subject_body}")
    return 0


def _do_undo(target: str | None, assume_yes: bool, force: bool) -> int:
    if is_dirty() and not force:
        print(
            _c(
                "Working tree has uncommitted changes. "
                "Re-run with --force to undo anyway (a backup branch will still be created).",
                _C.RED,
            ),
            file=sys.stderr,
        )
        return 2
    plan = plan_undo(target_selector=target)
    _print_plan(plan)
    if not _confirm(_c("Proceed?", _C.BOLD), assume_yes=assume_yes):
        print("Aborted.")
        return 1
    apply_undo(plan)
    print(_c("Done.", _C.GREEN))
    print(f"  Recover the previous state with: {_c('git checkout ' + plan.backup_branch, _C.CYAN)}")
    print(f"  Or roll forward with:           {_c('git undo redo', _C.CYAN)}")
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    return _do_undo(getattr(args, "to", None), args.yes, args.force)


def cmd_to(args: argparse.Namespace) -> int:
    return _do_undo(args.ref, args.yes, args.force)


def cmd_redo(args: argparse.Namespace) -> int:
    state = apply_redo()
    print(_c("Redone.", _C.GREEN), end=" ")
    print(f"HEAD restored to {state.previous_sha[:7]} (mode: --{state.mode}).")
    print(f"  Backup branch from the previous undo: {_c(state.backup_branch, _C.CYAN)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="git-undo",
        description=(
            "Friendly, safe undo for git operations. "
            "Wraps `git reflog` with automatic backup branches so you can always recover."
        ),
    )
    parser.add_argument("--version", action="version", version=f"git-undo {__version__}")
    # Top-level flags so that `git undo -y --to HEAD@{2}` works without `undo` subcommand.
    parser.add_argument(
        "--to",
        metavar="REF",
        default=None,
        help="Reset to a specific reflog selector, e.g. 'HEAD@{3}'.",
    )
    parser.add_argument("-y", "--yes", action="store_true", help="Skip the confirmation prompt.")
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Allow undoing when the working tree has uncommitted changes.",
    )
    parser.set_defaults(func=cmd_undo)

    sub = parser.add_subparsers(dest="cmd", metavar="<command>")

    p_undo = sub.add_parser(
        "undo",
        help="Undo the last operation (this is also the default with no subcommand).",
    )
    p_undo.add_argument(
        "--to",
        metavar="REF",
        default=None,
        help="Reset to a specific reflog selector, e.g. 'HEAD@{3}'.",
    )
    p_undo.add_argument("-y", "--yes", action="store_true", help="Skip the confirmation prompt.")
    p_undo.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Allow undoing when the working tree has uncommitted changes.",
    )
    p_undo.set_defaults(func=cmd_undo)

    p_list = sub.add_parser("list", help="Pretty-print the reflog (newest first).")
    p_list.add_argument("-n", type=int, default=20, help="Max entries to show (default: 20).")
    p_list.set_defaults(func=cmd_list)

    p_to = sub.add_parser(
        "to",
        help="Jump back to a specific reflog selector. Shortcut for `git-undo --to <ref>`.",
    )
    p_to.add_argument("ref", help="Reflog selector, e.g. 'HEAD@{3}'.")
    p_to.add_argument("-y", "--yes", action="store_true")
    p_to.add_argument("-f", "--force", action="store_true")
    p_to.set_defaults(func=cmd_to)

    p_redo = sub.add_parser("redo", help="Redo the last undo.")
    p_redo.set_defaults(func=cmd_redo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except GitError as e:
        print(_c(f"git error: {e}", _C.RED), file=sys.stderr)
        return 1
    except RuntimeError as e:
        print(_c(f"git-undo: {e}", _C.RED), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        return 130
