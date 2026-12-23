"""The plain data of the event feed: what a source finds, what is stored, and the caps.

Part of events/. Every string in an event comes from a member or a log entry, so the caps here
apply to all of them (they are applied in feed.py, for every producer).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field

KINDS = (
    "message",
    "mention",
    "join_request",
    "kick",
    "warning",
    "overlap",
    "conflict",
    "file_shared",
    "share_waiting",
)
# Kinds a member can cause at will; the others are rare, and no flood of these may cost one of them.
BULK_KINDS = frozenset({"message", "mention", "overlap", "conflict", "file_shared"})
# Kinds made from dated records: on a room's first pass, ones older than the baseline are history.
HISTORY_KINDS = frozenset({"message", "mention", "kick", "overlap", "file_shared"})
# The ones that stay quiet on later passes too: the signer who picks `ts` is the one whose news it
# is, so backdating hides only their own. A kick's `ts` is the kicker's, so it is never one.
SELF_DATED_KINDS = frozenset({"message", "mention", "file_shared"})
MAX_TEXT_CHARS = 4000
MAX_STRING_CHARS = 500
MAX_SHARED_PATHS = 50
MAX_SHARED_CHARS = 4000  # all of one event's `shared` paths together


class EventError(ValueError):
    """A bad event, cursor or request; the message says why."""


@dataclass(frozen=True)
class Found:
    """One thing a source saw. `key` is stable, so seeing it again makes no second event."""

    key: str
    kind: str
    who: str | None
    ts: int
    data: Mapping[str, object]


@dataclass(frozen=True)
class Event:
    """A stored event. `ts` is the signer's claim; `seq` alone orders the feed."""

    seq: int
    room: str
    kind: str
    who: str | None
    ts: int
    seen_at: int
    data: Mapping[str, object]


def is_own_removal(kind: str, data: Mapping[str, object]) -> bool:
    """Whether the event says we were removed: never held back from the brief."""
    return kind == "kick" and bool(data.get("is_me"))


@dataclass(frozen=True)
class RoomRow:
    """A room's baseline time and the facts last seen (to spot changes)."""

    since: int
    mode: str
    owner: str | None
    ended: bool


@dataclass(frozen=True)
class RoomNames:
    """A room's name and the names its members gave themselves (key -> name)."""

    room_name: str = "Room"
    people: Mapping[str, str] = field(default_factory=dict)


def dump_data(data: Mapping[str, object]) -> str:
    """An event's `data` as the JSON to store: UTF-8, not `\\u` escapes, which are far longer.
    A lone surrogate isn't UTF-8, so it alone stays escaped."""
    text = json.dumps(data, ensure_ascii=False)
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def cap_text(text: str, limit: int) -> tuple[str, bool]:
    """`text` cut to `limit` characters, and whether it was cut."""
    return text[:limit], len(text) > limit
