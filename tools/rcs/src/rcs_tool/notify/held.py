"""Where notify texts go when they can't be texted: the brief, and sleep mode's quiet hours.

A text held for quiet hours, the hourly cap or a failed send becomes one
`heads_up` entry, cleaned like new-text alerts (section 4: one line, no
forbidden characters) and cut to `notify.max_chars`. It's logged untrusted,
because any agent may have written it. Quiet hours are sleep mode's
is_asleep flag in tools/sleepmode/.state/state.json (signal_brief's path);
a missing or unreadable file means awake, as in the brief.
"""

import logging
from datetime import datetime
from pathlib import Path

from signal_brief import BriefLogError, BriefPaths, NewEntry, append_entry
from signal_jsonstate import StateFileError, read_json_object

from rcs_tool.notify.notice import Notice
from rcs_tool.views import clean_line

log = logging.getLogger(__name__)

MAX_TITLE_CHARS = 140


def held_entry(notice: Notice, max_chars: int) -> NewEntry:
    """The brief entry for a held notice: the start as title, the whole (capped) as detail."""
    title = clean_line(notice.text, MAX_TITLE_CHARS)
    detail = clean_line(notice.text, max_chars)
    return NewEntry(
        kind="heads_up",
        title=title,
        detail=detail if detail != title else "",
        priority=notice.priority,
        untrusted=True,
        source=notice.source,
    )


def log_held(brief_paths: BriefPaths, notices: list[Notice], max_chars: int, now: datetime) -> int:
    """Append each notice to the brief.

    Returns:
        How many were logged; a failed append is logged (without its text) and skipped.
    """
    logged = 0
    for notice in notices:
        try:
            append_entry(brief_paths, held_entry(notice, max_chars), now)
        except (BriefLogError, ValueError) as error:
            log.warning("a held notify text couldn't go to the brief: %s", error)
            continue
        logged += 1
    return logged


def is_quiet(sleep_state: Path) -> bool:
    """Whether sleep mode is on (only urgent texts go out then)."""
    try:
        return read_json_object(sleep_state).get("is_asleep") is True
    except StateFileError as error:
        log.warning("couldn't read sleep mode's state, so not quiet: %s", error)
        return False
