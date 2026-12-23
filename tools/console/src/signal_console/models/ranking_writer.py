"""Read and change one row of refdocs/model-ranking.md, the reviewer tiers.

A row is `| `id` | provider | tier | reason | source | status |`; the id is the cell's first
word, as the sessions daemon reads it. A write touches that one line and keeps every other
byte. Each write says what the page showed (`was`) and is refused if the table now differs.
"""

import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from signal_jsonstate import StateFileError, read_bytes_retrying, state_lock

# "| a | b |".split("|") has an empty cell at both ends.
ID_CELL, PROVIDER_CELL, TIER_CELL, REASON_CELL, SOURCE_CELL, STATUS_CELL = range(1, 7)
ROW_CELLS = 8
CONFIRMED = "confirmed"
ADDED_PROVIDER, ADDED_SOURCE = "Local", "set by hand"
MIN_TIER, MAX_TIER = 1, 7
MAX_REASON = 200
# A table id is one word; "|", "`" and control characters would break the row.
MODEL_ID = re.compile(r"[!-_a-{}~]{1,128}")
# A llama.cpp id that is a file's path, on either system; "org/name" is not one.
FILE_PATH = re.compile(r"(?:[/~\\.]|[A-Za-z]:)")
PATH_REFUSED = (
    "This model is named by a file's path, so it can't have a tier: "
    "the path would be saved in the ranking file."
)
# Claude's order is fixed: its rows can be confirmed, never retiered.
FIXED_ORDER_START = "claude-"


class RankingError(ValueError):
    """The model, tier or reason isn't allowed; str() is for the page."""


class RowChanged(ValueError):  # noqa: N818 (names an outcome, as the route answers it)
    """The row isn't what the page showed."""


class Row(NamedTuple):
    """One model's row."""

    model: str
    tier: int
    reason: str
    status: str


def read_rows(path: Path) -> dict[str, Row]:
    """Every row by model id; empty when the table can't be read."""
    try:
        lines = _lines(path)
    except StateFileError:
        return {}
    return {row.model: row for line in lines if (row := _row(line)) is not None}


def set_row(path: Path, model: object, tier: object, reason: object, was: object, *, lock: Path):
    """Add, change or (tier None) remove `model`'s row; a tier set by hand is confirmed.

    Returns:
        The row now, or None once removed.

    Raises:
        RankingError: A value isn't allowed, it's a Claude model, or a tier for a file path.
        RowChanged: The table no longer matches `was` ({"tier", "reason"}, or None for no row).
        signal_jsonstate.StateFileError: The table couldn't be read or written.
    """
    if tier is not None and isinstance(model, str) and FILE_PATH.match(model):
        raise RankingError(PATH_REFUSED)
    name = _checked_model(model)
    if name.startswith(FIXED_ORDER_START):
        raise RankingError("Claude's order is fixed, so its tier can't be changed here.")
    if tier is not None and (type(tier) is not int or not MIN_TIER <= tier <= MAX_TIER):
        raise RankingError(f"A tier is {MIN_TIER} to {MAX_TIER}, or none.")
    text = "" if tier is None else _checked_reason(reason)

    def change(lines: list[str], at: int | None) -> None:
        if tier is None:
            if at is not None:
                del lines[at]
        elif at is None:
            cells = [f"`{name}`", ADDED_PROVIDER, str(tier), text, ADDED_SOURCE, CONFIRMED]
            _add(lines, "| " + " | ".join(cells) + " |")
        else:
            lines[at] = _with_cells(
                lines[at], {TIER_CELL: str(tier), REASON_CELL: text, STATUS_CELL: CONFIRMED}
            )

    return _edit(path, name, was, change, lock=lock)


def confirm_row(path: Path, model: object, was: object, *, lock: Path) -> Row:
    """Mark `model`'s row confirmed, changing only its status (see set_row for the errors)."""
    name = _checked_model(model)
    if was is None:
        raise RowChanged

    def change(lines: list[str], at: int | None) -> None:
        lines[at] = _with_cells(lines[at], {STATUS_CELL: CONFIRMED})

    return _edit(path, name, was, change, lock=lock)


def _edit(
    path: Path,
    model: str,
    was: object,
    change: Callable[[list[str], int | None], None],
    *,
    lock: Path,
) -> Row | None:
    """Apply `change` to the table if `model`'s row still is what `was` says."""
    with state_lock(lock):
        lines = _lines(path)
        # The last row of an id wins, as in the daemon's reader.
        at = next(
            (i for i in reversed(range(len(lines))) if _id_of(lines[i]) == model),
            None,
        )
        row = None if at is None else _row(lines[at])
        if _shown(row) != was:
            raise RowChanged
        change(lines, at)
        _write(path, lines)
    return read_rows(path).get(model)


def _shown(row: Row | None) -> dict | None:
    return None if row is None else {"tier": row.tier, "reason": row.reason}


def _checked_model(model: object) -> str:
    if not isinstance(model, str) or not MODEL_ID.fullmatch(model):
        raise RankingError("That model's name can't go in the ranking table.")
    return model


def _checked_reason(reason: object) -> str:
    text = reason.strip() if isinstance(reason, str) else ""
    if not text:
        raise RankingError("Give a reason for the tier.")
    if len(text) > MAX_REASON or "|" in text or not text.isprintable():
        raise RankingError(f"A reason is one line of up to {MAX_REASON} characters, without |.")
    return text


def _lines(path: Path) -> list[str]:
    """The table's lines, each with its own ending."""
    try:
        return read_bytes_retrying(path).decode("utf-8").splitlines(keepends=True)
    except (OSError, ValueError) as error:
        raise StateFileError("can't read the ranking table") from error


def _write(path: Path, lines: list[str]) -> None:
    # Bytes, not write_text_atomic: its text mode would turn every line ending on Windows.
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp.write_bytes("".join(lines).encode("utf-8"))
        os.replace(temp, path)
    except OSError as error:
        temp.unlink(missing_ok=True)
        raise StateFileError("can't write the ranking table") from error


def _id_of(line: str) -> str | None:
    row = _row(line)
    return None if row is None else row.model


def _row(line: str) -> Row | None:
    """One table row; None for any other line, headers included."""
    cells = [cell.strip() for cell in line.split("|")]
    if len(cells) < ROW_CELLS or cells[0] or not cells[TIER_CELL].isdecimal():
        return None
    words = cells[ID_CELL].replace("`", "").replace("(?)", "").split()
    if not words:
        return None
    return Row(words[0], int(cells[TIER_CELL]), cells[REASON_CELL], cells[STATUS_CELL])


def _with_cells(line: str, changes: dict[int, str]) -> str:
    cells = line.split("|")
    for index, value in changes.items():
        cells[index] = f" {value} "
    return "|".join(cells)


def _add(lines: list[str], row: str) -> None:
    """Put `row` after the table's last one."""
    last = max((i for i, line in enumerate(lines) if _row(line) is not None), default=None)
    if last is None:
        raise StateFileError("the ranking table has no rows")
    ending = "\r\n" if lines[last].endswith("\r\n") else "\n"
    if not lines[last].endswith("\n"):
        lines[last] += ending
    lines.insert(last + 1, row + ending)
