"""Room settings and ending the room.

Part of membership/admin/sign.
"""

from typing import Any

from signal_rooms.log.rules import is_manager, is_owner
from signal_rooms.membership.admin.deps import AdminDeps, AdminError, open_room, sign

PAYER_RUNS_ON_TEXT = "The payer must be the owner or a manager."
PAYER_LIST_TEXT = "Only members can be in the payer list."


def check_payer(deps: AdminDeps, room_id: str, payer: Any) -> None:
    """The rules don't look inside a payer; refuse one that names a non-member.

    Raises:
        AdminError: the member who pays isn't the owner or a manager, or a list names a non-member.
    """
    if not isinstance(payer, dict):
        return  # the schema check says what's wrong with it
    state = open_room(deps, room_id).view.current()
    member = payer.get("member")
    if payer.get("runs_on") == "member" and not (
        isinstance(member, str) and (is_owner(state, member) or is_manager(state, member))
    ):
        raise AdminError(PAYER_RUNS_ON_TEXT)
    lists = [payer.get("include"), payer.get("exclude")]
    listed = [key for items in lists if isinstance(items, list) for key in items]
    if any(not isinstance(key, str) or key not in state.members for key in listed):
        raise AdminError(PAYER_LIST_TEXT)


def change_setting(deps: AdminDeps, room_id: str, key: str, value: Any) -> dict:
    """Change a room setting (`name`, `model` or `payer`)."""
    if key == "payer":
        check_payer(deps, room_id, value)
    return sign(deps, room_id, "setting", {"key": key, "value": value})


def end_room(deps: AdminDeps, room_id: str) -> dict:
    """End the room: members keep their copies, content stops."""
    return sign(deps, room_id, "end", {})
