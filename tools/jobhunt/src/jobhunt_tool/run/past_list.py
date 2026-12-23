"""Refuses a run when this PC's application list is behind: applying twice can't be undone.

Compares this PC's applications.csv and owner-applied.csv with GitHub's copies (read from git's
store, so no file is touched) and, on a PC that arrived by a move, with the old PC's list.
"""

import csv
import io
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from jobhunt_tool.schedule import Runner

LIST_REL = "life/areas/job-search/applications.csv"
# What the owner applied to themselves. No url or status column: every row is an application.
OWNER_REL = "life/areas/job-search/owner-applied.csv"
FETCH_TRIES = 5
FETCH_TIMEOUT_S = 60.0
FETCH_PAUSE_S = 30
_NO_GITHUB = "couldn't reach GitHub to check past applications; the next run tries again"


def run_git(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
    """Run git without a password prompt. A missing program or a timeout comes back as code -1."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError) as err:
        return -1, "", str(err)
    return done.returncode, done.stdout, done.stderr


def _rows(text: str, any_status: bool) -> dict[object, str]:
    """Each row's key (url, else company and title) and company: applied rows, or every row."""
    found = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        if not any_status and (row.get("status") or "").strip().lower() != "applied":
            continue
        url = (row.get("url") or "").strip().lower()
        company = (row.get("company") or "").strip()
        title = (row.get("title") or "").strip()
        found[url or (company.lower(), title.lower())] = company
    return found


def missing_applied(
    ours: str, theirs: str, ours_any_status: bool = False, theirs_any_status: bool = False
) -> list[str]:
    """Companies of rows applied in `theirs` and not applied in `ours` (both CSV texts).

    `ours_any_status` counts a row of ours whatever its status; `theirs_any_status` takes every
    row of theirs as an application.
    """
    mine = _rows(ours, ours_any_status)
    theirs_rows = _rows(theirs, theirs_any_status)
    return [company for key, company in theirs_rows.items() if key not in mine]


def _read(path: Path) -> str:
    """The list's text; empty with no file (then every row elsewhere counts as missing)."""
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return ""


def past_list_words(
    repo_root: Path, run: Runner = run_git, sleep: Callable[[float], None] = time.sleep
) -> str | None:
    """None when this PC's lists hold every application made elsewhere, else why not."""
    git = ["git", "-C", str(repo_root)]
    for attempt in range(FETCH_TRIES):
        if attempt:
            sleep(FETCH_PAUSE_S)
        if run([*git, "fetch", "--quiet", "origin", "main"], FETCH_TIMEOUT_S)[0] == 0:
            break
    else:
        return _NO_GITHUB
    missing = []
    for rel, every_row in ((LIST_REL, False), (OWNER_REL, True)):
        # ls-tree tells "GitHub has no list yet" (nothing) apart from a read that failed.
        code, listed, err = run([*git, "ls-tree", "origin/main", "--", rel], FETCH_TIMEOUT_S)
        theirs = ""
        if code == 0 and listed.strip():
            code, theirs, err = run([*git, "show", f"origin/main:{rel}"], FETCH_TIMEOUT_S)
        if code != 0:
            return f"couldn't read GitHub's copy of the application list: {err.strip()}"
        missing += missing_applied(_read(repo_root / rel), theirs, every_row, every_row)
    return _behind_github(repo_root, missing) or _behind_old_pc(repo_root)


def _behind_github(repo_root: Path, missing: list[str]) -> str | None:
    if not missing:
        return None
    jobs = "job already applied to isn't" if len(missing) == 1 else "jobs already applied to aren't"
    return (
        f"{len(missing)} {jobs} in this PC's list (first: {missing[0]}). "
        f"In {repo_root}: `git pull --rebase --autostash`, then start a run again. "
        "If you changed those rows here on purpose, commit and push them."
    )


def _behind_old_pc(repo_root: Path) -> str | None:
    """Rows the old PC never pushed: its list arrives as a plain file with a move."""
    state = repo_root / "tools" / "fleet" / ".state"
    if not (state / "arrival.json").exists():
        return None
    old = state / "old-applications.csv"
    if not old.is_file():
        return "the old PC's list of applications didn't arrive"
    # Any status of ours: a row changed by hand since the move, to "withdrawn" say, is still here.
    missing = missing_applied(_read(repo_root / LIST_REL), _read(old), ours_any_status=True)
    if not missing:
        return None
    jobs = "job from the old PC isn't" if len(missing) == 1 else "jobs from the old PC aren't"
    return (
        f"{len(missing)} {jobs} in this PC's list. Add them from {old} to "
        "applications.csv, commit and push."
    )
