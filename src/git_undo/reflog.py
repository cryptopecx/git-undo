"""Read and classify entries from `git reflog`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .git import git

_DATED_SELECTOR_RE = re.compile(r"\{([^}]+)\}\s*$")


@dataclass
class ReflogEntry:
    sha: str
    selector: str  # e.g. "HEAD@{0}"
    op: str  # normalized operation name (commit, reset, rebase, ...)
    subject: str  # full reflog subject line
    timestamp: str  # ISO-8601 strict timestamp

    @property
    def short_sha(self) -> str:
        return self.sha[:7]

    @property
    def subject_body(self) -> str:
        """Subject with the leading 'op: ' prefix stripped (if present)."""
        if ":" in self.subject:
            return self.subject.split(":", 1)[1].strip()
        return self.subject


_KNOWN_OPS = (
    "commit",
    "reset",
    "rebase",
    "checkout",
    "merge",
    "cherry-pick",
    "pull",
    "clone",
    "revert",
    "amend",
)


def classify(subject: str) -> str:
    """Normalize a reflog subject like 'commit (amend): foo' -> 'commit'."""
    head = subject.split(":", 1)[0].strip().lower()
    for known in _KNOWN_OPS:
        if head.startswith(known):
            # Treat `commit (amend)` separately so users can see it
            if known == "commit" and "amend" in head:
                return "amend"
            return known
    return head or "unknown"


def read_reflog(n: int | None = None, cwd: Path | None = None) -> list[ReflogEntry]:
    """Return reflog entries, newest first. n=None means all."""
    # Primary pass: canonical selectors (HEAD@{N}) and subjects.
    fmt = "%H%x09%gd%x09%gs"
    args = ["reflog", f"--format={fmt}"]
    if n is not None:
        args.extend(["-n", str(n)])
    out = git(*args, cwd=cwd)

    # Second pass: reflog timestamps. `--date=iso-strict` embeds the timestamp
    # in the selector (e.g. `HEAD@{2026-05-31T17:30:00+00:00}`); we extract it.
    date_args = ["reflog", "--date=iso-strict", "--format=%gd"]
    if n is not None:
        date_args.extend(["-n", str(n)])
    dated = git(*date_args, cwd=cwd).splitlines()

    entries: list[ReflogEntry] = []
    for i, line in enumerate(out.splitlines()):
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        sha, selector, subject = parts[:3]
        ts = ""
        if i < len(dated):
            m = _DATED_SELECTOR_RE.search(dated[i])
            if m:
                ts = m.group(1)
        entries.append(
            ReflogEntry(
                sha=sha,
                selector=selector,
                op=classify(subject),
                subject=subject,
                timestamp=ts,
            )
        )
    return entries
