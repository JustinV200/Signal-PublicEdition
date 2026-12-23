"""End a direct message, and block a person.

Part of dm/. Either person's leave ends it for both; the copy is never deleted, so the old
messages stay readable.
"""

from typing import Any

from signal_rooms.dm.known import admin_of, dm_entry
from signal_rooms.dm.start import DM_LOCK
from signal_rooms.membership import admin
from signal_rooms.membership.join import JoinDeps, open_room
from signal_rooms.store import counts_as_blocked, set_blocked


def end_dm(deps: JoinDeps, room_id: str, block: bool) -> dict[str, Any]:
    """Leave the direct message, blocking the other person first if `block`.

    Returns:
        `{"ended", "blocked"}`.

    Raises:
        JoinError, AdminError: no such direct message, or the leave was refused (a block asked
            for is saved already).
        StoreError, OSError: something couldn't be read or written.
    """
    partner = dm_entry(deps, room_id).dm
    with DM_LOCK:
        if block:  # first, so it holds even if the leave fails
            set_blocked(deps.state_dir, partner, True)
        if not open_room(deps, room_id).ended:
            admin.leave_room(admin_of(deps), room_id, False)
    return {"ended": True, "blocked": counts_as_blocked(deps.state_dir, partner)}


def block_person(deps: JoinDeps, member: str, on: bool) -> dict[str, bool]:
    """Block or unblock `member`.

    Raises:
        StoreError, OSError: the list couldn't be read or written.
    """
    set_blocked(deps.state_dir, member, on)
    return {"blocked": on}
