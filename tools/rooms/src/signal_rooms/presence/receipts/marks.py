"""A read mark, the `receipt_batch` item fields, and working out who has read which message.

Part of presence/receipts. A mark is the (author, aseq) of the latest message read. Those two
name one accepted item, but aseq counts per author, so marks are compared only by their
message's position in the thread.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from signal_rooms.chat import Message
from signal_rooms.checks import (
    CheckError,
    check_object,
    hex_field,
    int_field,
    list_field,
    object_field,
    one_of,
)

THREADS = ("chat", "agent")

_MARK = object_field({"thread": one_of(*THREADS), "author": hex_field(), "aseq": int_field()})
_BATCH = {"marks": list_field(_MARK, len(THREADS), 1)}


@dataclass(frozen=True)
class Mark:
    """The latest message somebody read in one thread."""

    thread: str
    author: str
    aseq: int


def batch_fields(marks: Collection[Mark]) -> dict[str, Any]:
    """The fields of a `receipt_batch` item."""
    return {"marks": [asdict(mark) for mark in marks]}


def parse_batch(fields: object) -> list[Mark] | None:
    """The marks of a `receipt_batch` item's fields, or None when they are malformed."""
    try:
        data = check_object(fields, _BATCH)
    except CheckError:
        return None
    marks = [Mark(**mark) for mark in data["marks"]]
    return marks if len({m.thread for m in marks}) == len(marks) else None


def further(messages: Sequence[Message], marks: Iterable[Mark]) -> int | None:
    """The highest position in `messages` any of this thread's `marks` names, or None.

    A mark naming a message we don't hold is ignored; it counts once we have synced it.
    """
    named = {(mark.author, mark.aseq) for mark in marks}
    found = [i for i, m in enumerate(messages) if (m.author, m.aseq) in named]
    return max(found, default=None)


def seen_by(messages: Sequence[Message], positions: Mapping[str, int]) -> dict[str, list[str]]:
    """Message hash -> the readers whose latest read message by somebody else it is.

    `positions` is reader key -> position read up to; leave ourselves out of it.
    """
    seen: dict[str, list[str]] = {}
    for reader, position in positions.items():
        for message in reversed(messages[: position + 1]):
            if message.author != reader:
                seen.setdefault(message.hash, []).append(reader)
                break
    return seen
