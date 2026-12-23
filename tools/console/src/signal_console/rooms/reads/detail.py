"""The parts of a room's detail: their names and what reads each (contract 4.3).

Part of rooms/reads. `head` is read by head.py; it always comes and isn't wrapped as a part.
"""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from signal_console.rooms import RoomsService
from signal_console.rooms.reads import people_parts, work_parts
from signal_console.rooms.reads.calls import RoomReads

PART_NAMES = (
    "head",
    "members",
    "codes",
    "history",
    "files",
    "agent",
    "skills",
    "settings",
    "reports",
    "code",
    "shares",
)


def part_readers(
    service: RoomsService, reads: RoomReads
) -> dict[str, Callable[[], Awaitable[Any]]]:
    """A reader for every part but `head`; each raises RoomsError on its required call."""
    return {
        "members": partial(people_parts.members_part, reads),
        "codes": partial(people_parts.codes_part, reads),
        "history": partial(people_parts.history_part, reads),
        "reports": partial(people_parts.reports_part, reads),
        "files": partial(work_parts.files_part, reads),
        "agent": partial(work_parts.agent_status_part, reads),
        "skills": partial(work_parts.room_skills_part, reads),
        "settings": partial(work_parts.settings_part, service, reads),
        "code": partial(work_parts.code_part, reads),
        "shares": partial(work_parts.shares_part, reads),
    }
