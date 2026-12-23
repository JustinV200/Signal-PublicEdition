"""The direct messages as the console lists them: one row per person, and the open requests.

Part of dm/.
"""

from typing import Any

from signal_rooms.dm.known import OPEN, Dm, current, folder_flags, load_dms
from signal_rooms.dm.requests import load_requests
from signal_rooms.identity import fingerprint
from signal_rooms.membership.join import JoinDeps, names_from_log, room_name, shared_people
from signal_rooms.store import counts_as_blocked


def list_dms(deps: JoinDeps) -> dict[str, Any]:
    """`{dms: [...], requests: [...]}`, both sorted by the person's key or the card's time.

    Raises:
        JoinError, StoreError: a state file can't be read.
    """
    by_person: dict[str, list[Dm]] = {}
    for dm in load_dms(deps):
        by_person.setdefault(dm.entry.dm, []).append(dm)
    people = shared_people(deps, {deps.own_key})
    rows = []
    for person, dms in sorted(by_person.items()):
        shown = current(dms)
        if shown is not None:
            rows.append(_row(deps, shown, dms, people.get(person, {}).get("name")))
    open_with = {row["person"] for row in rows if row["state"] == OPEN}
    requests = [
        _request(deps, request)
        for request in load_requests(deps.state_dir, deps.clock())
        if request["author"] not in open_with
        and not counts_as_blocked(deps.state_dir, request["author"])
    ]
    return {"dms": rows, "requests": requests}


def _name(deps: JoinDeps, room_id: str, key: str) -> str | None:
    room = deps.engine.rooms.get(room_id)
    return names_from_log(room).get(key) if room else None


def _row(deps: JoinDeps, shown: Dm, dms: list[Dm], shared_name: str | None) -> dict[str, Any]:
    person, room_id = shown.entry.dm, shown.entry.room_id
    newest = sorted(dms, key=lambda d: d.entry.added_at, reverse=True)
    return {
        "room": room_id,
        "person": person,
        # Their own name in the direct message once they joined, else one from a shared room.
        "name": _name(deps, room_id, person) or shared_name,
        "fingerprint": fingerprint(bytes.fromhex(person)),
        "state": shown.status,
        **folder_flags(shown.log, deps.own_key, person),
        "files_folder": shown.entry.files_folder,
        "blocked": counts_as_blocked(deps.state_dir, person),
        "older": [d.entry.room_id for d in newest if d.joined and d is not shown],
    }


def _request(deps: JoinDeps, request: dict[str, Any]) -> dict[str, Any]:
    person, via = request["author"], request["via_room"]
    room = deps.engine.rooms.get(via)
    return {
        "person": person,
        "name": _name(deps, via, person) or request["create"]["body"].get("owner_name"),
        "fingerprint": fingerprint(bytes.fromhex(person)),
        "room": {"id": via, "name": room_name(room) if room else "Room"},
        "at": request["at"],
    }
