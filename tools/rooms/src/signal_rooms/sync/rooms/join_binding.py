"""Whether a join entry is bound to the code or invite it names (the gate's join check).

Part of sync/rooms. The log rules refuse a join without a good pass, so an honest replica never
holds one that is unbound; one that is is an offense (log/rules/join_pass.py, spec 7.7).
Only an entry the join builds on counts (found by walking its parent chain), so the verdict
doesn't depend on what else a replica happens to hold. A join whose code or invite entry isn't
among its ancestors at hand is left to the trial, as before.

Cost: the gate looks the named entry up once; one that is missing, or isn't a code_create or
invite (the room's public create entry, say), is left to the trial with no walk (the rules reject
it there, so it is never stored). Otherwise it walks at most MAX_GAP parents up from the join,
stopping at the create entry or a missing parent, and a join whose named entry isn't reached is
left to the trial too. The early check is only an optimisation, since replay checks the pass
anyway. So a reply costs at most (joins in it) x (MAX_GAP + 1) lookups, with the joins capped by
frame size, and every replica reaches the same verdict because the chain fixes it.
"""

from collections.abc import Callable

from signal_rooms.log import VerifiedRecord
from signal_rooms.log.rules import check_join_pass

# The entry op a join names, by the join's op, and the body field that names it.
_REF_FIELD = {"join_request": "via", "invite_accept": "invite"}
_REF_OP = {"join_request": "code_create", "invite_accept": "invite"}
MAX_GAP = 1024  # most parent steps the gate walks to find the code or invite a join names


class Ancestry:
    """Entry lookup (reply and log) and the bounded ancestor walk; one per reply."""

    def __init__(self, lookup: Callable[[str], VerifiedRecord | None]) -> None:
        self._lookup = lookup

    def get(self, entry_hash: str) -> VerifiedRecord | None:
        """The entry (from the reply or the log), or None."""
        return self._lookup(entry_hash)

    def find(self, record: VerifiedRecord, wanted: str) -> VerifiedRecord | None:
        """Entry `wanted` if it is within MAX_GAP parents above `record` on a chain we hold."""
        current = record
        for _ in range(MAX_GAP):
            parent = current.body["parent"]
            if parent is None:
                return None
            if parent == wanted:
                return self._lookup(wanted)
            current = self._lookup(parent)
            if current is None:
                return None
        return None


def binding_problem(record: VerifiedRecord, ancestry: Ancestry) -> str | None:
    """Why join `record` is bad against the entry it names, else None.

    The named entry counts only when `ancestry` finds it among `record`'s ancestors.
    """
    op = record.body["op"]
    if op == "dm_join":  # it names no code or invite: the room's create entry names the joiner
        create = ancestry.get(record.body["room"])
        if create is None or create.body.get("dm_with") == record.author:
            return None
        return "only the person a direct message names can join it"
    wanted = record.body[_REF_FIELD[op]]
    named = ancestry.get(wanted)
    if named is None or named.body["op"] != _REF_OP[op]:
        return None  # nothing to check against; the trial's rules decide
    ref = ancestry.find(record, wanted)
    if ref is None:
        return None
    if op == "invite_accept" and ref.body["invitee"] != record.author:
        return "only the invitee can accept an invite"
    return check_join_pass(ref.body["pass_key"], record.author, record.body)
