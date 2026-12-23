"""The one check behind everything a person approves: does the page tell all of the daemon's reply?

Part of rooms/shapes. A shape builds the page's JSON, then says in the daemon's own fields what
that JSON tells (`told`). `is_told` compares that with the reply itself, so a value that was
dropped, defaulted, cut or cleaned away on its way to the page can't go unnoticed.
"""

import unicodedata
from dataclasses import dataclass
from typing import Any

from signal_console.rooms.shapes.fields import is_shown, line

HIDDEN = ("Cc", "Cf")  # controls and invisible characters; the daemon refuses them in names


@dataclass(frozen=True)
class MayBeEmpty:
    """A told value for which null, blank or an empty list is honest."""

    value: Any


NOT_SHOWN = object()  # told for a field the page leaves out on purpose; it may be missing


def _is_same_text(sent: str, told: object) -> bool:
    """`told` is `sent`, or `sent` tidied for people (spaces, characters with no picture).

    Text that shows nothing may be told as nothing.
    """
    if sent == told:
        return True
    if not isinstance(told, str | None) or any(unicodedata.category(c) in HIDDEN for c in sent):
        return False
    return line(sent, len(sent)) == told if told else not is_shown(sent)


def is_told(sent: object, told: object) -> bool:
    """Whether the page tells everything in `sent`, the daemon's reply.

    Both must have the same fields, with the same types and values, and lists as long. Nothing
    may be null, blank or empty unless it is a MayBeEmpty. So a field a newer daemon adds makes
    the reply unusable until it is told, or named as NOT_SHOWN.
    """
    may_be_empty = isinstance(told, MayBeEmpty)
    if may_be_empty:
        told = told.value
    if isinstance(told, dict):
        if not isinstance(sent, dict) or not sent.keys() <= told.keys():
            return False
        return all(
            value is NOT_SHOWN or (field in sent and is_told(sent[field], value))
            for field, value in told.items()
        )
    if isinstance(told, list):
        if not isinstance(sent, list) or len(sent) != len(told) or not (told or may_be_empty):
            return False
        return all(map(is_told, sent, told))
    if isinstance(sent, str):
        return _is_same_text(sent, told) and (may_be_empty or is_shown(told))
    return type(sent) is type(told) and sent == told and (may_be_empty or told is not None)
