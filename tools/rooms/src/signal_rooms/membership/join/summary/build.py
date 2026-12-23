"""Build the pre-join summary: who is in the room, what the mode allows, who pays, what is sent.

Part of membership/join/summary. The summary's `hash` is what a join request commits to
(`summary` field), so a joiner can only confirm what it was shown; if the room changes (a new
member, a new setting), the hash changes and the joiner must look again.
"""

import hashlib
from collections.abc import Callable
from typing import Any

from signal_rooms.identity import fingerprint
from signal_rooms.log.rules import RoomState, is_manager, is_owner
from signal_rooms.membership.join.deps import JoinDeps, open_room
from signal_rooms.membership.join.summary import texts
from signal_rooms.membership.join.summary.labels import KnownPeople, known_people, label
from signal_rooms.membership.join.summary.names import names_from_log, room_name
from signal_rooms.signing import canonical_bytes
from signal_rooms.sync import OpenRoom


def person(
    key: str, state: RoomState, names: dict[str, str], known: KnownPeople, own_key: str
) -> dict[str, Any]:
    """One person card: key, fingerprint, the name they gave, their role and our label."""
    name = names.get(key)
    kind, words = label(key, name, own_key, known)
    role = "owner" if is_owner(state, key) else "manager" if is_manager(state, key) else "member"
    return {
        "key": key,
        "fingerprint": fingerprint(bytes.fromhex(key)),
        "name": name,
        "role": role,
        "label": kind,
        "label_text": words,
    }


def person_maker(deps: JoinDeps, room: OpenRoom) -> Callable[[str], dict[str, Any]]:
    """`who(key)`: a person card judged against the room's state as it is now."""
    names = names_from_log(room)
    known = known_people(deps.engine, deps.own_key, room.room_id)
    with room.lock:
        state = room.view.current()
    return lambda key: person(key, state, names, known, deps.own_key)


def _ordered_members(state: RoomState) -> list[str]:
    """Owner, then managers by promotion, then the rest by standing."""
    managers = sorted(state.managers, key=state.managers.__getitem__)
    ranked = sorted(state.members, key=state.members.__getitem__)
    head = [k for k in [state.owner, *managers] if k in state.members]
    return list(dict.fromkeys(head + ranked))


def build_summary(deps: JoinDeps, room_id: str) -> dict[str, Any]:
    """The summary of the room as our copy of its log shows it now (with its `hash`)."""
    room = open_room(deps, room_id)
    who = person_maker(deps, room)
    with room.lock:
        state = room.view.current()
        members = [who(key) for key in _ordered_members(state)]
    payer = state.settings.get("payer")
    payer_key = (payer or {}).get("member")
    payer_person = who(payer_key) if payer_key else None
    summary = {
        "room": room_id,
        "name": room_name(room),
        "members": members,
        "mode": state.mode,
        "mode_line": texts.MODE_LINES[state.mode],
        "allows": texts.MODE_ALLOWS[state.mode],
        "payer": {
            "runs_on": (payer or {}).get("runs_on", "asker"),
            "member": payer_person,
            "text": texts.payer_text(
                payer, payer_person and payer_person["name"], members, deps.own_key
            ),
        },
        "join_report": {
            "automatic": texts.JOIN_REPORT_AUTOMATIC,
            "opt_in": texts.JOIN_REPORT_OPT_IN,
            "opt_in_ticked": [],
        },
        "ip_notice": texts.IP_NOTICE,
        "full_trust_warning": texts.FULL_TRUST_WARNING if state.mode == "full_trust" else None,
    }
    return {**summary, "hash": hashlib.sha256(canonical_bytes(summary)).hexdigest()}
