"""Vet log entries a peer sends before they are stored (a peer must not be able to fill our disk).

Part of sync/rooms. LogStore keeps every validly signed entry, orphans included, so without this
gate a peer could push endless signed entries from throwaway keys (or from a key that left or was
kicked, forking from before it went): they would fill the "missing parents" list, hide the real
tips and persist (spec 7.9). Two steps:

1. Structure (here). An entry must verify (signature, shape, room), have been asked for (or be an
   ancestor of one asked for, or come in a cut reply) and sit on a held parent or one earlier in
   the reply. A join that isn't bound to its code or invite by a good pass (or an invite_accept
   by someone but the invitee) is bad too, judged only against a code or invite entry the join
   builds on (join_binding.py), so every replica reaches the same verdict. Anything else is bad.
2. A trial replay learns which keys are anchored; their entries are kept, joins by new keys
   are capped, and the rest is skipped or bad (trial.py).
"""

from collections.abc import Callable, Collection
from typing import Any, NamedTuple

from signal_rooms.log import LogStore, VerifiedRecord, validate_entry
from signal_rooms.log.entries.links import links_of
from signal_rooms.sync.rooms.join_binding import Ancestry, binding_problem
from signal_rooms.sync.rooms.reply_tree import ancestors
from signal_rooms.sync.rooms.trial import JOIN_OPS, GateRoom, judge_by_trial

__all__ = ["GateRoom", "Vetted", "vet_entries"]


class Vetted(NamedTuple):
    """Records to store (parent first), how many were bad, and hashes skipped without offense."""

    records: list[object]
    bad: int
    skipped: frozenset[str]


def vet_entries(
    records: list[object],
    asked: Collection[str],
    room: GateRoom,
    verify: Callable[[object], Any],
) -> Vetted:
    """Vet one reply's records for the hashes `asked`. Entries we hold are skipped silently."""
    raw, entries, bad = _verified(records, room.room_id, room.log, verify)
    cut = _is_cut(entries, asked, room.log)
    allowed = set(entries) if cut else ancestors(entries, asked)
    bad += len(entries) - len(allowed)
    pending = [h for h in entries if h in allowed and room.log.get(h) is None]
    order, orphans = _parent_first(entries, pending, room.log)
    judged = judge_by_trial(entries, order, room, cut)
    return Vetted([raw[h] for h in judged.kept], bad + orphans + judged.bad, judged.skipped)


def _verified(
    records: list[object], room_id: str, log: LogStore, verify: Callable[[object], Any]
) -> tuple[dict[str, object], dict[str, VerifiedRecord], int]:
    """(wire record by hash, verified record by hash, bad count) for records of this room.

    Checks what LogStore will (signature, entry shape, room) before the trial reads the bodies,
    and drops joins that aren't bound to their code or invite (counted bad).
    """
    raw: dict[str, object] = {}
    entries: dict[str, VerifiedRecord] = {}
    bad = 0
    for record in records:
        try:
            verified = verify(record)
            body = validate_entry(verified.body)
        except ValueError:  # EntryError is a ValueError too
            bad += 1
            continue
        if (verified.hash if body["op"] == "create" else body["room"]) != room_id:
            bad += 1
            continue
        raw[verified.hash] = record
        entries[verified.hash] = verified
    ancestry = Ancestry(lambda ref: entries.get(ref) or log.get(ref))  # one memo per reply
    unbound = [
        h for h, r in entries.items() if r.body["op"] in JOIN_OPS and binding_problem(r, ancestry)
    ]
    for entry_hash in unbound:
        del entries[entry_hash], raw[entry_hash]
    return raw, entries, bad + len(unbound)


def _is_cut(entries: dict[str, VerifiedRecord], asked: Collection[str], log: LogStore) -> bool:
    """Whether a reply was cut short: non-empty, yet missing an asked entry we still lack.

    The server cuts by count or by bytes and sends each chain oldest first, so a cut reply may
    hold only ancestors of what we asked for.
    """
    return bool(entries) and any(h not in entries and log.get(h) is None for h in asked)


def _parent_first(
    entries: dict[str, VerifiedRecord], pending: list[str], log: LogStore
) -> tuple[list[str], int]:
    """(the entries whose parent is held or earlier in the reply, parent first; orphan count)."""
    order: list[str] = []
    placed: set[str] = set()
    while pending:
        later = []
        for entry_hash in pending:
            links = links_of(entries[entry_hash].body)
            if all(link in placed or log.get(link) is not None for link in links):
                order.append(entry_hash)
                placed.add(entry_hash)
            else:
                later.append(entry_hash)  # parent unknown yet; maybe later in this reply
        if len(later) == len(pending):
            return order, len(later)  # orphans: their parent is neither held nor in this reply
        pending = later
    return order, 0
