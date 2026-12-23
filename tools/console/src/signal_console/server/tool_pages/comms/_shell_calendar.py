"""calendar_events: this month's and the coming weeks' events, for a desktop shell's calendar.

Leading `_`: discovery skips this module. Read only, through `calendar agenda`, at most once a
minute (MinuteCache). Unlike the calendar page it has no cached fallback: the cache starts at
now and holds no reminders, and a shell keeps what it read last. Declined invitations are left out.
"""

import json
from datetime import datetime
from typing import Any

from signal_console.server.tool_pages.comms._shared import MinuteCache, cli, shown
from signal_console.server.tool_pages.comms.calendar import (
    DETAIL_CHARS,
    NAME_CHARS,
    PROJECT,
    TIME_CHARS,
    TITLE_CHARS,
    UNREADABLE,
)
from signal_console.server.tool_pages.frame import ToolReadError

# The most the calendar tool reads at once: from the 1st, always at least the month after too.
DAYS = "60"
ID_CHARS = 1024  # Google's own limit for an event id
DECLINED = "declined"

_cache: MinuteCache[dict[str, Any]] = MinuteCache()


async def calendar_events() -> dict[str, Any]:
    """`{events: [{id, start, end, allDay, title, calendar, reminders}], skipped: [name]}`.

    Times are as `calendar agenda --json` gives them: local ISO 8601, or dates for an all-day
    event, whose `end` is the day after. `reminders` is the owner's popup reminders, in minutes
    before the start. `skipped` names calendars that couldn't be read.

    Raises:
        ToolReadError: The calendar tool failed or printed something unreadable.
    """
    now = datetime.now().astimezone()
    return await _cache.get(now, lambda: _read(now))


async def _read(now: datetime) -> dict[str, Any]:
    first = now.date().replace(day=1).isoformat()
    result = await cli.run(PROJECT, "agenda", "--json", "--from", first, "--days", DAYS)
    if result.code != 0:
        raise ToolReadError(shown(cli.error_words(result), DETAIL_CHARS))
    try:
        agenda = json.loads(result.stdout)
        events = [_event(raw) for raw in agenda["events"] if raw["invite"] != DECLINED]
        skipped = [shown(name, NAME_CHARS) for name in agenda["skipped"]]
    except (ValueError, TypeError, KeyError) as error:
        raise ToolReadError(UNREADABLE) from error
    return {"events": events, "skipped": skipped}


def _event(raw: dict[str, Any]) -> dict[str, Any]:
    end = raw["end"]
    return {
        "id": shown(raw["id"], ID_CHARS),
        "start": shown(raw["start"], TIME_CHARS),
        "end": None if end is None else shown(end, TIME_CHARS),
        "allDay": raw["all_day"] is True,
        "title": shown(raw["title"], TITLE_CHARS),
        "calendar": shown(raw["calendar"], NAME_CHARS),
        "reminders": [int(minutes) for minutes in raw["reminders"] or ()],
    }
