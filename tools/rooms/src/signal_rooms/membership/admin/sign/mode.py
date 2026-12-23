"""Change the room's mode (owner) and opt in to it (member).

Part of membership/admin/sign. A move down applies to everyone at once; a move up applies to a
member only once it opts in, after seeing the room's summary again (spec 7.7a).
"""

from collections.abc import Callable

from signal_rooms.membership.admin.deps import AdminDeps, AdminError, open_room, sign

STALE_TEXT = "The room changed since you looked; review it again."
TRUST_TEXT = 'Tick "I know these people" to opt in to Full trust.'


def change_mode(deps: AdminDeps, room_id: str, mode: str) -> dict:
    """The owner moves the room to `mode`."""
    return sign(deps, room_id, "mode_change", {"mode": mode})


def opt_in(
    deps: AdminDeps,
    room_id: str,
    summary_hash: str,
    trust_confirm: bool,
    summary: Callable[[str], dict],
) -> dict:
    """Opt in to the room's current mode, once we've seen exactly what it is now.

    `summary(room_id)` builds the fresh summary (join's `build_summary`); its `hash` must be the
    one the member looked at, and Full trust also needs the "I know these people" tick.

    Raises:
        AdminError: the summary changed, the tick is missing, or the rules refuse (already there).
    """
    with open_room(deps, room_id).lock:  # so nothing lands between the look and the signature
        fresh = summary(room_id)
        if fresh["hash"] != summary_hash:
            raise AdminError(STALE_TEXT)
        if fresh["mode"] == "full_trust" and not trust_confirm:
            raise AdminError(TRUST_TEXT)
        return sign(deps, room_id, "opt_in", {"mode": fresh["mode"]})
