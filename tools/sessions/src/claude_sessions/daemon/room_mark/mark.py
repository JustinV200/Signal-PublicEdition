"""RoomMark: the sign that an agent has been given text from a room (the spec's room tag).

A mark belongs to the agent and to its conversation (see memory.py). It is only
ever raised, never cleared. This leaf module imports nothing from
daemon.session, since daemon.session imports it.
"""

import re
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

# room_origin of a spreading mark whose room id isn't known.
UNKNOWN_ROOM = "unknown"
_ROOM_ID = re.compile(r"[0-9a-f]{64}")
# How much of a room id a note shows.
SHORT_ROOM_CHARS = 8


class Cause(StrEnum):
    """Why an agent is marked."""

    ROOM_TEXT = "room_text"  # Room text was sent to it.
    AGENT = "agent"  # Text from a marked agent reached it.
    UNKNOWN_HISTORY = "unknown_history"  # Signal can't know what it has read. Doesn't spread.


@dataclass(frozen=True)
class RoomMark:
    """One agent's or conversation's mark.

    Attributes:
        cause: Why it is marked.
        room: The room (64 hex), or None when unknown.
        via: The id of the agent the text came through, or None.
        at: When (epoch s), or None when unknown.
    """

    cause: Cause
    room: str | None = None
    via: str | None = None
    at: float | None = None

    @property
    def does_spread(self) -> bool:
        """Whether text from an agent with this mark marks whoever reads it."""
        return self.cause is not Cause.UNKNOWN_HISTORY

    def to_json(self) -> dict[str, Any]:
        """The mark as JSON-ready data."""
        return {**asdict(self), "cause": self.cause.value}

    @classmethod
    def from_json(cls, data: object, now: float) -> "RoomMark":
        """Rebuild a saved mark. Extra keys are ignored.

        A cause this version doesn't know (a later version's) reads as ROOM_TEXT,
        so it never turns into the weak mark for good. A time outside 0 to now
        is dropped: formatting an odd one would break every listing.

        Args:
            data: One decoded mark.
            now: The current time (epoch s).

        Raises:
            ValueError: data isn't an object, or a key is missing or of a wrong type.
        """
        if not isinstance(data, dict) or not {"cause", "room", "via", "at"} <= set(data):
            raise ValueError("a room mark needs cause, room, via and at")
        cause, room, via, at = (data[key] for key in ("cause", "room", "via", "at"))
        is_texts = all(value is None or isinstance(value, str) for value in (room, via))
        is_time = at is None or (isinstance(at, int | float) and not isinstance(at, bool))
        if not (isinstance(cause, str) and is_texts and is_time):
            raise ValueError("a room mark field has the wrong type")
        cause = Cause(cause) if cause in Cause else Cause.ROOM_TEXT
        if at is not None and not 0 <= at <= now:
            at = None
        return cls(cause, clean_room(room) if room else None, via, at)


# What a saved mark that can't be read stands for.
UNREADABLE = RoomMark(Cause.UNKNOWN_HISTORY)


def clean_room(value: str) -> str | None:
    """value if it is a room id (64 lowercase hex), else None."""
    return value if _ROOM_ID.fullmatch(value) else None


def stronger(old: RoomMark | None, new: RoomMark | None) -> RoomMark | None:
    """The stronger of two marks: a spreading one beats unknown_history, which beats none.

    On a tie the old one stays, so a mark's first cause is kept.
    """
    return new if _strength(new) > _strength(old) else old


def _strength(mark: RoomMark | None) -> int:
    if mark is None:
        return 0
    return 2 if mark.does_spread else 1


def mark_words(mark: RoomMark) -> str:
    """The note that says an agent is marked. Ids only: a room's name is member-written."""
    if mark.cause is Cause.UNKNOWN_HISTORY:
        return (
            "Marked: Signal can't tell what this conversation has read. "
            "Desktop control will refuse it."
        )
    room = mark.room[:SHORT_ROOM_CHARS] if mark.room else "unknown room"
    via = f", through agent {mark.via}" if mark.via else ""
    return (
        f"Marked: this agent was given text from a room ({room}){via}. "
        "Desktop control will refuse it from now on."
    )
