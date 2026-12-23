"""What names our membership of a room.

Part of sync/. Room settings (choices/) and the folder sync record (files/) are tied to it, so
neither outlives the membership it was made in.
"""

import hashlib
from typing import Any

_LEAVE = frozenset({"leave"})


def admission_of(engine: Any, room_id: str) -> str | None:
    """What names our membership of the room (the sync engine's view), or None if not a member.

    It is the hash of our join request. Not of the entry that admitted us: when votes are
    concurrent, a later entry can re-order them and change which one completed the join. Create,
    reinstate and rotate entries have no request, so their own hash names the membership.

    Once any leave of ours is stored, or the log placed a cut-off of ours (a kick or leave), the
    name is a hash over that and every such entry. A leave counts whether or not the log placed
    it: a re-order that drops one must not bring permissions back. A placed kick counts because
    an old request can be voted on again after one. Refused kicks don't: the log also stores the
    ones the rules refused, so any member could rename us at will.
    """
    room = engine.rooms.get(room_id)
    if room is None:
        return None
    with room.lock:
        if room.view.room_id is None:
            return None
        name = let_in_by(room)
        if name is None:
            return None
        ends = set(own_entries(room, _LEAVE))
        state = room.view.current()
        cutoff = state.cutoffs.get(room.own_key)
        if cutoff is not None:
            ends.add(cutoff.entry)
        # A direct message's folder going off: the next on starts a fresh sync record, so a file
        # deleted meanwhile isn't read as a delete for the other person.
        if state.dm is not None and state.dm.off:
            ends.add(state.dm.off)
    if not ends:
        return name
    return hashlib.sha256("".join([name, *sorted(ends)]).encode()).hexdigest()


def let_in_by(room: Any) -> str | None:
    """The join request that let us in, or the create, reinstate or rotate entry that did;
    None if we aren't a member or that entry isn't stored.

    The caller holds `room.lock` and has checked `room.view.room_id`.
    """
    state = room.view.current()
    # `admitted` keeps a former member's hash, so ask `members` too.
    if room.own_key not in state.members:
        return None
    admitted_by = state.admitted[room.own_key]
    entry = room.log.get(admitted_by)
    return None if entry is None else entry.body.get("request", admitted_by)


def own_entries(room: Any, ops: frozenset[str]) -> list[str]:
    """The sorted hashes of stored entries we authored with an op in `ops`, placed or not.

    The caller holds `room.lock`.
    """
    records = (room.log.get(h) for h in room.log.hashes())
    return sorted(
        record.hash
        for record in records
        if record is not None and record.author == room.own_key and record.body["op"] in ops
    )
