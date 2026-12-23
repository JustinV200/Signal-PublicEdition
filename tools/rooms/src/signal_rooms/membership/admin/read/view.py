"""The room as the admin console shows it: who is what, what we may do, who still has to opt in.

Part of membership/admin/read. Every role comes from the replayed log, never from a claim.
"""

from collections.abc import Mapping
from typing import Any

from signal_rooms.identity import fingerprint
from signal_rooms.log.rules import (
    RoomState,
    can_change_settings,
    can_clear,
    effective_mode,
    is_manager,
    is_owner,
)
from signal_rooms.membership.admin.change_words import MODE_NAMES
from signal_rooms.membership.admin.deps import AdminDeps, open_room
from signal_rooms.membership.admin.recovery_code import code_waiting
from signal_rooms.store import get_room


def role_of(state: RoomState, key: str) -> str:
    """ "owner", "manager" or "member" (a plain member, or a key that isn't in the room)."""
    return "owner" if is_owner(state, key) else "manager" if is_manager(state, key) else "member"


def _can(state: RoomState, key: str) -> dict[str, bool]:
    """What `key` may sign now (the rules still check each entry)."""
    owner, staff = is_owner(state, key), is_owner(state, key) or is_manager(state, key)
    return {
        "kick_members": staff,
        "kick_managers": owner,
        "promote_demote": owner,
        "grants": staff,
        "powers": owner,
        "settings": can_change_settings(state, key),
        "mode": owner,
        "end": owner,
        "transfer": owner,
        "clear": can_clear(state, key),
    }


def _person(key: str, names: Mapping[str, str]) -> dict[str, Any]:
    return {"key": key, "fingerprint": fingerprint(bytes.fromhex(key)), "name": names.get(key)}


def _member(state: RoomState, key: str, names: Mapping[str, str]) -> dict[str, Any]:
    mode = effective_mode(state, key) or state.mode
    opted_in = mode == state.mode
    person = _person(key, names)
    label = person["name"] or person["fingerprint"]
    return {
        **person,
        "role": role_of(state, key),
        "standing": state.members[key],
        "grants": sorted(state.grants.get(key, ())),
        "powers": sorted(state.powers.get(key, ())),
        "mode": mode,
        "opted_in": opted_in,
        "opt_in_text": None if opted_in else f"{label}: still {MODE_NAMES[mode]} (hasn't opted in)",
    }


def room_view(deps: AdminDeps, room_id: str, names: Mapping[str, str]) -> dict[str, Any]:
    """The admin view of a room; `names` maps keys to the names members gave themselves."""
    room = open_room(deps, room_id)
    own = deps.identity.identity_public_key
    with room.lock:
        state = room.view.current()
        own_status = room.own_status()
    members = [_member(state, key, names) for key in sorted(state.members, key=state.members.get)]
    entry = get_room(deps.state_dir, room_id)
    yours = next((m for m in members if m["key"] == own), None)
    settings = state.settings
    return {
        "room": room_id,
        "name": settings.get("name"),
        "mode": state.mode,
        "mode_name": MODE_NAMES[state.mode],
        "ended": state.ended,
        "own_status": own_status,
        "index_status": entry.status if entry else None,
        "you": {"key": own, "role": role_of(state, own), "can": _can(state, own)},
        "members": members,
        "kicked": [_person(key, names) for key in sorted(state.kicked)],
        "settings": {
            "name": settings.get("name"),
            "model": settings.get("model"),
            "payer": settings.get("payer"),
        },
        "recovery_code_waiting": code_waiting(deps, room_id),
        "opt_in_needed": yours is not None and not yours["opted_in"],
    }
