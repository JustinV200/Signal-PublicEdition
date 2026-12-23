"""Closing a family: a newer wait in a family supersedes the older open ones.

Rules: only a waiting log with a family supersedes (a family on other kinds is
stored and does nothing yet). Members already resolved are left alone. A stale or
aged member is still an open wait, so it is superseded. A same-key re-log folds as
usual and isn't a supersede. append_locked (away, reopen) never supersedes, so
reopening an old member doesn't close the newer one; the next family log will.
"""

from signal_brief.log.entry import Entry, LineState, new_op_id


def supersede_changes(current: list[Entry], newest: Entry) -> list[tuple[Entry, LineState]]:
    """The older open waits in `newest`'s family, each paired with its superseded state.

    Args:
        current: The folded log (each key's last line).
        newest: The wait just logged, with a family.

    Returns:
        The changes to write (one shared op id), or [] if nothing is older and open.
    """
    older = [
        entry
        for entry in current
        if entry.key != newest.key
        and entry.content.family == newest.content.family
        and entry.is_open_wait
        and entry.seq < newest.seq
    ]
    state = LineState(True, "superseded", new_op_id())
    return [(entry, state) for entry in older]
