"""`jobhunt status`, on both systems: status.ps1's words and codes, plus `going`.

The move tool reads `going` on both systems. The console and setup use this on Linux only.
Read-only: it writes nothing and starts nothing.
"""

import re
import sys
import time
from pathlib import Path

from jobhunt_tool import paths
from jobhunt_tool.one_pc import may_run
from jobhunt_tool.run.lock import is_locked
from jobhunt_tool.run.log_lines import (
    END_WORDS,
    NOT_STARTED,
    SKIP_LINES,
    START_FAIL_LINES,
    STOP_LINE,
)
from jobhunt_tool.run.run_log import newest_logs, read_log

_STAMP = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
# Whole lines only: claude's output, copied into the log, may quote these words.
_END = re.compile(rf"^{_STAMP} {END_WORDS} (-?\d+)\r?$", re.MULTILINE)
_STOP = re.compile(rf"^{_STAMP} {STOP_LINE}\r?$", re.MULTILINE)
_NOT_STARTED = re.compile(rf"^{_STAMP} {NOT_STARTED}(.*?)\r?$", re.MULTILINE)
_NAME_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2})-(\d{2})(\d{2})")
# A Windows log with no end line this old is a run that was killed.
_MAX_RUN_S = 4 * 60 * 60


def read_status(platform: str = sys.platform) -> tuple[int, dict]:
    """(exit code, {going, words, fix, command})."""
    logs = newest_logs(paths.LOGS_DIR)
    going = _is_going(logs, platform)
    refusal = None
    if platform != "win32" and not going:
        refusal = may_run(paths.REPO_ROOT, paths.STATE_DIR, platform)
    code, words, fix = (1, refusal, None) if refusal else _last_run(logs, going, platform)
    return code, {"going": going, "words": words, "fix": fix, "command": None}


def _is_real(text: str) -> bool:
    return not any(line in text for line in SKIP_LINES)


def _is_going(logs: list[Path], platform: str) -> bool:
    if is_locked(paths.LOGS_DIR / "run.lock", platform):
        return True
    if platform != "win32":
        return False
    # A killed run.ps1 frees the lock but can leave claude running.
    for log in logs:
        text = read_log(log)
        if not _is_real(text):
            continue
        never_ran = any(line in text for line in (*START_FAIL_LINES, NOT_STARTED))
        return not never_ran and not _END.search(text) and _is_recent(log)
    return False


def _is_recent(log: Path) -> bool:
    return time.time() - log.stat().st_mtime < _MAX_RUN_S


def _run_time(name: str) -> str:
    """2026-11-17-120001.log -> 2026-11-17 12:00"""
    found = _NAME_TIME.match(name)
    return f"{found[1]} {found[2]}:{found[3]}" if found else name


def _last_run(logs: list[Path], going: bool, platform: str) -> tuple[int, str, str | None]:
    """The newest real run's (code, words, fix)."""
    for log in logs:
        text = read_log(log)
        if not _is_real(text):
            continue
        when = _run_time(log.name)
        fix = f"See tools/jobhunt/.logs/{log.name}."
        if any(line in text for line in START_FAIL_LINES):
            return 1, f"the last run ({when}) couldn't start", fix
        refused = _NOT_STARTED.search(text)
        if refused:
            return 1, f"the last run ({when}) didn't start: {refused[1]}", fix
        ends = _END.findall(text)
        if ends:
            return _ended(int(ends[-1]), _STOP.search(text) is not None, when, fix)
        # On Linux the lock is certain; on Windows a young log may still be running.
        if going or (platform == "win32" and _is_recent(log)):
            return 0, f"a run is going (started {when})", None
        return 1, f"the last run ({when}) stopped without finishing", fix
    if going:
        return 0, "a run is going", None
    return 0, "set up, no run yet", "It runs on its schedule once the schedule step is done."


def _ended(code: int, stopped: bool, when: str, fix: str) -> tuple[int, str, str | None]:
    if stopped:
        return 0, f"last run stopped by you ({when})", None
    if code == 0:
        return 0, f"last run finished ({when})", None
    return 1, f"the last run ({when}) ended with code {code}", fix
