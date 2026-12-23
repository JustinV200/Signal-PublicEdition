"""The text of a desktop dialog: our lines first, other people's text labelled and last."""

import textwrap
from dataclasses import dataclass
from typing import Any

from signal_confirm import sanitize_text

from signal_console.rooms.errors import RoomsError, daemon_error
from signal_console.rooms.power.visible import visible

# Cuts for values that something else identifies (a key, room id, hash or count). File names,
# sources, repos and branches are never cut.
NAME_CUT, AUTHOR_CUT, SAMPLE_CUT = 48, 16, 50
# The dialog cuts the middle out over 2,000 characters and scrolls past 20 lines of 72.
MAX_SHOWN_CHARS = 1900
MAX_SHOWN_LINES = 18
WRAP_CHARS = 64
# The dialog's font is proportional: every other character counts twice in the estimate.
NARROW = frozenset("0123456789abcdefghijklnopqrstuvxyz -_.,:;/\\'\"()[]<>")
TOO_LONG = "That is too long to show on the desktop, so it can't be allowed there."


def said(label: str, text: object, cut_at: int | None = None) -> str:
    """One line of other people's text: `label: "text"`, hidden characters written out.

    Args:
        label: Our word for what the value is; the line starts with it.
        text: The daemon's raw value.
        cut_at: The most characters of it to show, saying so when cut.

    Raises:
        RoomsError: `daemon_error` when `text` isn't a string.
    """
    if not isinstance(text, str):
        raise daemon_error()
    if not text:
        return f"{label}: (none)"
    shown = visible(text)
    if cut_at is None or len(shown) <= cut_at:
        return f'{label}: "{shown}"'
    cut = shown[:cut_at]
    escape = cut.rfind("<U+")
    if escape >= 0 and ">" not in cut[escape:]:  # never half of a <U+…>
        cut = cut[:escape]
    return f'{label}: "{cut}…" (cut)'


def _rows(line: str) -> int:
    """About how many screen lines `line` takes in the dialog."""
    widened = "".join(char if char in NARROW else "xx" for char in line)
    return max(1, len(textwrap.wrap(widened, WRAP_CHARS)))


@dataclass(frozen=True)
class Question:
    """What one dialog asks.

    Attributes:
        title: Ours, always.
        fixed: Our lines and checked values (keys, hashes, counts), shown first.
        theirs: Lines made by `said`, shown after `fixed`.
        room: The room's name, by `said`: shown last and not compared, so a rename by another
            member can't block the owner. The room's id belongs in `fixed`.
        compared: What must not change while the dialog is up, not shown.
    """

    title: str
    fixed: tuple[str, ...]
    theirs: tuple[str, ...] = ()
    room: tuple[str, ...] = ()
    compared: tuple[Any, ...] = ()

    def message(self) -> str:
        """The dialog's body, exactly as it will be shown.

        Raises:
            RoomsError: 409 `refused` when the dialog would scroll, cut or change it.
        """
        lines = (*self.fixed, *self.theirs, *self.room)
        text = "\n".join(lines)
        # The dialog shows each line as `sanitize_text` leaves it (a stray newline included)
        # and collapses blank lines, so every line must already be that.
        if (
            len(text) > MAX_SHOWN_CHARS
            or any(not line or sanitize_text(line, MAX_SHOWN_CHARS) != line for line in lines)
            or sum(map(_rows, lines)) > MAX_SHOWN_LINES
        ):
            raise RoomsError(409, "refused", TOO_LONG)
        return text

    def same_as(self, other: "Question") -> bool:
        """Whether everything that must still hold is unchanged (the room's name aside)."""
        mine = (self.title, self.fixed, self.theirs, self.compared)
        return mine == (other.title, other.fixed, other.theirs, other.compared)
