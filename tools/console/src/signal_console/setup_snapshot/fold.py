"""Fold a finished read into the held snapshot without undoing a write made while it ran."""

from collections.abc import Sequence

from signal_console.setup_snapshot.bookkeeping import Bookkeeping
from signal_console.setup_snapshot.model import StatusSnapshot
from signal_console.setup_snapshot.rows import merge_rows


def fold_read(
    held: StatusSnapshot | None,
    fresh: StatusSnapshot,
    tools: Sequence[str] | None,
    started_at: int,
    book: Bookkeeping,
) -> StatusSnapshot | None:
    """The snapshot after a read that began at generation `started_at`, or None to keep `held`.

    A full read is dropped when everything was written to since it began. Rows written to
    since (and the task list, when anything was) keep their held values.
    """
    is_full = tools is None
    if held is None:
        return fresh
    if is_full and book.all_touched > started_at:
        return None  # the whole read may be stale
    rows = merge_rows(held.rows, fresh.rows, book.kept_ids(started_at), is_full)
    is_stale = book.autostart_touched > started_at
    autostart = held.autostart if is_stale else fresh.autostart
    error = held.autostart_error if is_stale else fresh.autostart_error
    return StatusSnapshot(rows, autostart, error, fresh.checked_at)
