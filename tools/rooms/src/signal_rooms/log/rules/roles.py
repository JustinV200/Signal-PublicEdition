"""Role and permission queries over a RoomState. Pure reads; nothing here changes a state."""

from signal_rooms.log.rules.op_rule import EntryView
from signal_rooms.log.rules.state import MODE_LEVELS, RoomState


def is_owner(state: RoomState, key: str) -> bool:
    """Whether `key` is the room's one owner."""
    return key == state.owner


def is_manager(state: RoomState, key: str) -> bool:
    """Whether `key` is a manager (the owner is not one)."""
    return key in state.managers


def is_member(state: RoomState, key: str) -> bool:
    """Whether `key` is in the room (the owner and managers are members too)."""
    return key in state.members


def is_in_membership(state: RoomState, entry: EntryView, key: str) -> bool:
    """Whether `entry` was signed in member `key`'s current membership, not one a kick or leave
    ended.

    It came after their admission, or it was signed on top of that kick or leave: then it is this
    membership's even if another entry than the one its author saw let `key` back in. Their
    admission is their own request, so by place only: a second device's higher number proves
    nothing. A lower one does: `key` signed that before they asked.
    """
    admission = state.admitted.get(key, "")
    request, cutoff = state.requests.get(admission), state.cutoffs.get(key)
    if request is not None and entry.author == key and entry.body["seq"] < request.seq:
        return False
    return entry.came_after(admission) or (cutoff is not None and entry.sits_on(cutoff.entry))


def is_plain_member(state: RoomState, key: str) -> bool:
    """A member who is neither owner nor manager."""
    return is_member(state, key) and not is_owner(state, key) and not is_manager(state, key)


def _manager_has(state: RoomState, key: str, power: str) -> bool:
    return power in state.powers.get(key, frozenset()) and is_manager(state, key)


def _member_has(state: RoomState, key: str, grant: str) -> bool:
    return is_plain_member(state, key) and grant in state.grants.get(key, frozenset())


def can_invite(state: RoomState, key: str) -> bool:
    """Owner; a manager with the invite power; a member with the invite grant."""
    return (
        is_owner(state, key)
        or _manager_has(state, key, "invite")
        or _member_has(state, key, "invite")
    )


def can_override(state: RoomState, key: str) -> bool:
    """Owner; any manager; a member with the approve_joins grant."""
    return (
        is_owner(state, key) or is_manager(state, key) or _member_has(state, key, "approve_joins")
    )


def can_change_settings(state: RoomState, key: str) -> bool:
    """Owner; any manager; a member with the settings grant."""
    return is_owner(state, key) or is_manager(state, key) or _member_has(state, key, "settings")


def can_clear(state: RoomState, key: str) -> bool:
    """Owner; a manager with the clear power."""
    return is_owner(state, key) or _manager_has(state, key, "clear")


def can_manage_shared_files(state: RoomState, key: str) -> bool:
    """Owner; a manager with the shared_files power; a member with the shared_files grant."""
    return (
        is_owner(state, key)
        or _manager_has(state, key, "shared_files")
        or _member_has(state, key, "shared_files")
    )


def successor(state: RoomState, leaving: str) -> str | None:
    """Next owner by rule: earliest-promoted manager, else the longest-standing member."""
    managers = {k: i for k, i in state.managers.items() if k != leaving}
    if managers:
        return min(managers, key=managers.__getitem__)
    members = {k: i for k, i in state.members.items() if k != leaving}
    return min(members, key=members.__getitem__) if members else None


def effective_mode(state: RoomState, key: str) -> str | None:
    """The mode `key` actually runs at (it may sit below the room mode until it opts in)."""
    if not is_member(state, key):
        return None
    if state.dm is not None:  # the folder needs both people in, and both saying yes
        both = len(state.members) == 2 and state.members.keys() <= state.dm.yes
        return "chat_folder" if both else "chat_only"
    mode = state.member_modes.get(key, state.mode)
    return mode if MODE_LEVELS[mode] <= MODE_LEVELS[state.mode] else state.mode


def mode_allows(mode: str | None, needed: str) -> bool:
    """Whether someone at `mode` may have what needs `needed` (None: not a member, so no).

    `needed` is a mode, compared by level, or "files": shared files, which Full trust and a
    direct message's folder have.
    """
    if mode is None:
        return False
    if needed == "files":
        return mode in ("full_trust", "chat_folder")
    return MODE_LEVELS[mode] >= MODE_LEVELS[needed]
