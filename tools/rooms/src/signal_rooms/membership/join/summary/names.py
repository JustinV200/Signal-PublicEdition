"""Display names members gave themselves in the log, and a room's name.

Part of membership/join/summary. The log has no name table: the owner's name rides on `create`
(`owner_name`), everyone else's on their own `join_request` or `invite_accept`. They are text
people chose, so they are labels only, never identity (the key is).
"""

from signal_rooms.log import VerifiedRecord
from signal_rooms.sync import OpenRoom

_NAMING_OPS = ("create", "join_request", "invite_accept", "dm_join")


def _placed(room: OpenRoom, record: VerifiedRecord) -> bool:
    """Whether the replay placed this entry (a dropped one reads as its parent's state)."""
    parent = record.body["parent"]
    here = room.view.state_at(record.hash)
    return here is not None and (parent is None or here is not room.view.state_at(parent))


def names_from_log(room: OpenRoom) -> dict[str, str]:
    """Author key -> the name they gave: `create`'s owner_name, else their highest-seq join name.

    Only placed entries count, so an entry the rules dropped can't name anyone.
    """
    names: dict[str, str] = {}
    seqs: dict[str, int] = {}
    with room.lock:  # one replay for both state_at reads in _placed
        for entry_hash in room.log.hashes():
            record = room.log.get(entry_hash)
            if record is None or record.body["op"] not in _NAMING_OPS or not _placed(room, record):
                continue
            body = record.body
            name = body.get("owner_name") if body["op"] == "create" else body.get("name")
            if name and body["seq"] >= seqs.get(record.author, 0):
                names[record.author], seqs[record.author] = name, body["seq"]
    return names


def room_name(room: OpenRoom) -> str:
    """The room's name: the latest `name` setting, else the one in its create entry."""
    with room.lock:
        if room.view.room_id is None:
            return "Room"
        named = room.view.current().settings.get("name")
        if named:
            return named
        create = room.log.get(room.room_id)
        return create.body["name"] if create else "Room"
