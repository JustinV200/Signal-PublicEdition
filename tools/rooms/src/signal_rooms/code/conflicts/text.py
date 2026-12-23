"""The one-line text of a conflict warning, for events and the panel."""

from collections.abc import Callable

from signal_rooms.code.conflicts.model import ConflictWarning

MAX_SHOWN_PATHS = 10


def warning_text(warning: ConflictWarning, name_of: Callable[[str], str]) -> str:
    """One line naming the members and the conflicted paths (at most 10, then "and N more").

    `name_of` maps a fingerprint to a display name. Paths come from our own snapshot only.
    """
    shown = warning.shared[:MAX_SHOWN_PATHS]
    rest = len(warning.shared) - len(shown)
    paths = ", ".join(shown) + (f" and {rest} more" if rest else "")
    me = name_of(warning.member)
    if warning.other is None:
        who = f"{me}'s work would conflict with main"
    else:
        who = f"{me}'s and {name_of(warning.other)}'s work would conflict"
    return f"Conflict in {warning.repo}: {who} in {paths}"
