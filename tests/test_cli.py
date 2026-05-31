from __future__ import annotations

from pathlib import Path

from git_undo.cli import main
from tests.conftest import commit_file


def test_cli_version(capsys):
    rc = 0
    try:
        main(["--version"])
    except SystemExit as e:
        rc = e.code
    assert rc == 0
    out = capsys.readouterr().out
    assert "git-undo" in out


def test_cli_list(git_repo: Path, capsys):
    commit_file(git_repo, "a.txt", "one", "add a")
    rc = main(["list", "-n", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "HEAD@{0}" in out
    assert "commit" in out


def test_cli_undo_yes(git_repo: Path, capsys):
    commit_file(git_repo, "a.txt", "one", "add a")
    rc = main(["undo", "-y"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "About to undo" in out
    assert "Done." in out


def test_cli_undo_then_redo(git_repo: Path, capsys):
    commit_file(git_repo, "a.txt", "one", "add a")
    assert main(["undo", "-y"]) == 0
    assert main(["redo"]) == 0
    out = capsys.readouterr().out
    assert "Redone." in out


def test_cli_undo_rejects_dirty_tree(git_repo: Path, capsys):
    commit_file(git_repo, "a.txt", "one", "add a")
    (git_repo / "a.txt").write_text("dirty")  # uncommitted change
    rc = main(["undo", "-y"])
    assert rc == 2
    err = capsys.readouterr().err
    assert "uncommitted" in err


def test_cli_to_subcommand(git_repo: Path, capsys):
    commit_file(git_repo, "a.txt", "one", "add a")
    commit_file(git_repo, "b.txt", "two", "add b")
    rc = main(["to", "HEAD@{1}", "-y"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "HEAD@{1}" in out
