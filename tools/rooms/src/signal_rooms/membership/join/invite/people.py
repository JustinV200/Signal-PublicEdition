"""Who we can invite by name: members of our other rooms who aren't in this one yet.

Part of membership/join/invite. A person is offered only with a node bound in the room we share
(that node is where their invite card goes), so the card and the pass request travel over a
link that room's rules already authenticate.
"""

from typing import Any

from signal_rooms.identity import fingerprint
from signal_rooms.membership.join.deps import JoinDeps, open_room
from signal_rooms.membership.join.summary import names_from_log, room_name


def invite_people(deps: JoinDeps, room_id: str) -> list[dict[str, Any]]:
    """People we could invite to `room_id`, by name; the first shared room by name wins.

    Each row: `{key, name, fingerprint, node, via_room, via_room_name}`.
    """
    here = open_room(deps, room_id)
    with here.lock:
        skip = {*here.view.current().members, deps.own_key}
    found = shared_people(deps, skip, not_room=room_id)
    return sorted(found.values(), key=lambda row: (row["name"] or "").casefold())


def shared_people(
    deps: JoinDeps, skip: set[str], not_room: str | None = None
) -> dict[str, dict[str, Any]]:
    """Key -> row (as `invite_people`) for everyone we share a room with, `skip` left out; the
    first shared room by name wins. Direct messages aren't rooms here."""
    others = [
        (room_name(room), room)
        for room in deps.engine.rooms.all()
        if room.room_id != not_room and room.own_status() == "member"
    ]
    found: dict[str, dict[str, Any]] = {}
    for name_of_room, room in sorted(others, key=lambda pair: pair[0].casefold()):
        names = names_from_log(room)
        with room.lock:
            state = room.view.current()
            endpoints = {key: state.endpoints.get(key) for key in state.members}
        for key, node in endpoints.items():
            if key in skip or key in found or not node:
                continue
            found[key] = {
                "key": key,
                "name": names.get(key),
                "fingerprint": fingerprint(bytes.fromhex(key)),
                "node": node,
                "via_room": room.room_id,
                "via_room_name": name_of_room,
            }
    return found
