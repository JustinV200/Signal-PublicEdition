"""Reading the job runner's runs: `status.ps1`'s words as a state, and the run logs.

Pure apart from reading files. `status.ps1` prints one JSON line `{words, fix, command}` and
exits 1 when the last run failed; the words decide the rest.
"""

import re
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.frame import clean_text

LOGS_FOLDER = ("tools", "jobhunt", ".logs")
# run.ps1's log names: <yyyy-MM-dd-HHmmss>.log (candidates-*.csv and run.lock are not runs).
LOG_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{6}\.log$")
# `(2026-12-15 14:00)` or `(started 2026-12-15 14:00)` in status.ps1's words.
WORDS_TIME = re.compile(r"\((?:started )?(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\)")
# The words that start each state (status.ps1's own).
STATE_WORDS = (
    ("a run is going", "going"),
    ("last run finished", "finished"),
    ("last run stopped by you", "stopped"),
    ("set up, no run yet", "none"),
)
TAIL_LINES = 8
TAIL_LINE_CHARS = 300
# How far back from the end of a log the tail looks.
TAIL_BYTES = 64 * 1024
EXIT_FAILED = 1


def logs_folder(repo_root: Path) -> Path:
    """Where run.ps1 writes its logs."""
    return repo_root.joinpath(*LOGS_FOLDER)


def run_state(code: int, summary: dict[str, Any] | None) -> dict[str, Any]:
    """The view's `run` block from `status.ps1`'s exit code and summary line."""
    if summary is None:
        return _run("unknown", "status.ps1 printed nothing the console can read", None)
    words = str(summary.get("words", ""))
    fix = summary.get("fix")
    fix = fix if isinstance(fix, str) else None
    if code == EXIT_FAILED:
        return _run("failed", words, fix)
    state = next((s for start, s in STATE_WORDS if words.startswith(start)), "unknown")
    return _run(state if code == 0 else "unknown", words, fix)


def _run(state: str, words: str, fix: str | None) -> dict[str, Any]:
    found = WORDS_TIME.search(words)
    return {"state": state, "words": words, "fix": fix, "at": found.group(1) if found else None}


def newest_log(folder: Path) -> str | None:
    """The newest run log's name (names are timestamps), or None when there is none."""
    try:
        names = [e.name for e in folder.iterdir() if LOG_NAME.match(e.name) and e.is_file()]
    except OSError:
        return None
    return max(names, default=None)


def log_tail(path: Path, count: int = TAIL_LINES) -> list[str]:
    """The last `count` non-empty lines of a log, cleaned and cut. run.ps1 may be appending."""
    try:
        with path.open("rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - TAIL_BYTES))
            text = handle.read().decode("utf-8", "replace")
    except OSError:
        return []
    lines = [line for line in text.splitlines() if line.strip()]
    return [clean_text(line, TAIL_LINE_CHARS) for line in lines[-count:]]
