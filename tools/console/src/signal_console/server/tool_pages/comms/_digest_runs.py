"""Where the mail digest is: going, or ended, read from its log and `state.json`'s time.

`state.json` can't tell a run's start from its end: a run saves it twice (before Claude starts,
with every editable file added to `needs_review`, and at its end), and the assignment checker
saves it too (it logs to its own file, never to the digest log). So the digest's log decides:
a run is going from its `run starting` line until the first state save after its end line.
The lock can't be probed (`is_locked` takes it for a moment, and the console must never touch
it) and the detached process can't be seen, so a start older than the run limit is a run that
died, not one still going. Leading `_`: discovery skips this module; `mail_digest` imports it.
"""

import re
from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

LOG_LINE = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) [A-Z]+ (.*)")
LOG_TIME = "%Y-%m-%d %H:%M:%S,%f"
START_MARK = "run starting; windows "  # digest/report.py log_windows
DRY_RUN_MARK = "dry run, not starting claude"  # digest/run.py: logs a start, never ends
END_MARKS = ("run done (cost ", "run failed: ", "mail digest run crashed")
COST_AT_START = re.compile(r"run done \(cost ([0-9.]+) USD\)")
# schedule.psd1's TimeLimitMinutes: Task Scheduler kills a run by then, so an open start
# (or an end never saved) older than this is a run that died, not one still going.
RUN_LIMIT_S = 45 * 60
# Run now's background process logs its start line within seconds; past this, nothing started.
START_GRACE_S = 2 * 60


class RunMarks(NamedTuple):
    """The digest log's latest marks, as Unix seconds (None when not in the scanned lines)."""

    started_at: float | None  # latest START_MARK line
    closed_at: float | None  # latest END_MARKS or DRY_RUN_MARK line
    ended_at: float | None  # latest END_MARKS line
    cost: str | None  # its cost when that end line is a `run done` line


class RunPhase(NamedTuple):
    """Where the digest is, for one read."""

    since: float | None  # when the going run started; None when none is going
    is_from_page: bool  # that run is the one Run now started
    finished_end: float | None  # the latest end line with a state save at or after it


def read_marks(lines: Iterable[str]) -> RunMarks:
    """The latest start, close and end among the log's lines (oldest first).

    Only a line's message start counts: the log quotes model and mail text with `%r`
    mid-line, so a mark inside quoted text is never the runner's own.
    """
    started = closed = ended = None
    cost = None
    for line in lines:
        parsed = LOG_LINE.match(line)
        if not parsed:  # a traceback line, or one the console cut
            continue
        try:
            at = datetime.strptime(parsed.group(1), LOG_TIME).timestamp()
        except ValueError:
            continue
        message = parsed.group(2)
        if message.startswith(START_MARK):
            started = at
        elif message.startswith(DRY_RUN_MARK):
            closed = at
        elif message.startswith(END_MARKS):
            closed = ended = at
            match = COST_AT_START.match(message)
            cost = match.group(1) if match else None
    return RunMarks(started, closed, ended, cost)


def _is_saved(end: float | None, state_mtime: float | None) -> bool:
    """Whether state.json was saved at or after `end` (the log's ms are truncated, so the end
    save's mtime is always at or after its line)."""
    return end is not None and state_mtime is not None and state_mtime >= end


def _going_since(
    marks: RunMarks, state_mtime: float | None, page_start: float | None, now: float
) -> float | None:
    """When the going run started, or None when no run is going."""
    started, closed, ended = marks.started_at, marks.closed_at, marks.ended_at
    # Pending page start: Run now was pressed and the run hasn't logged anything yet.
    is_pending = page_start is not None and now - page_start < START_GRACE_S
    if is_pending and not any(m is not None and m >= page_start for m in (started, closed)):
        return page_start
    # Open: a start line with no end line after it.
    if started is not None and now - started < RUN_LIMIT_S and (closed is None or started > closed):
        return started
    # Saving: the end line is logged, its state save isn't yet.
    if ended is not None and now - ended < RUN_LIMIT_S and not _is_saved(ended, state_mtime):
        # A run that crashed before its start line has no start of its own: the latest
        # start is an older run's, so its end stands in for it.
        is_own_start = started is not None and 0 <= ended - started < RUN_LIMIT_S
        return started if is_own_start else ended
    return None


def run_phase(
    marks: RunMarks, state_mtime: float | None, page_start: float | None, now: float
) -> RunPhase:
    """The phase from the marks, state.json's modified time, Run now's press time and now."""
    since = _going_since(marks, state_mtime, page_start, now)
    finished = marks.ended_at if _is_saved(marks.ended_at, state_mtime) else None
    is_from_page = since is not None and page_start is not None and since >= page_start
    return RunPhase(since, is_from_page, finished)


class RunEndWatch:
    """The last run end the page wrote rows for, and the review flags it left.

    The flags are compared only at run ends, so a checker's saves never write rows; a file
    the checker left flagged gets its row at the next digest end.
    """

    def __init__(self) -> None:
        self._has_end = False
        self._end: float | None = None
        self._flags: frozenset[str] | None = None

    def note_busy(self, finished_end: float | None) -> None:
        """A read while a run is going: only the first read of all sets the end baseline."""
        if not self._has_end:
            self._has_end, self._end = True, finished_end

    def run_ended(self, finished_end: float | None, flags: frozenset[str]) -> frozenset[str] | None:
        """An idle read. None when no new run has ended (or this is the baseline); else the
        review flags that end added (empty when the flags before are unknown)."""
        if not self._has_end:
            self._has_end, self._end, self._flags = True, finished_end, flags
            return None
        if finished_end is None or finished_end == self._end:
            if self._flags is None:  # the first idle read after a console start mid-run
                self._flags = flags
            return None
        before = self._flags
        self._end, self._flags = finished_end, flags
        return frozenset() if before is None else flags - before
