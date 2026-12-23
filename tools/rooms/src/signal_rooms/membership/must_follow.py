"""Which parent a new log entry is signed on: the head, or the last entry above what it needs.

Part of membership; entry_parent.py tries this parent first. The head is the entry placed last, and
it needn't sit on the entries that matter: someone's late entry on an old parent can sort last and
become everyone's head. What is signed there counts today, but a later arrival can re-order the log
so that it comes before the kick, request or vote it depends on, and is dropped. An entry signed on
top of those can't come before them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from signal_rooms.log.order import LogGraph
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.membership.log_copy import LoggedRoom
from signal_rooms.signing import SignedRecord

JOIN_OPS = frozenset({"join_request", "invite_accept", "dm_join"})
VOTE_OPS = frozenset({"approve", "deny", "override"})


@dataclass(frozen=True)
class Unsigned:
    """An entry about to be signed: enough of one to choose its parent."""

    author: str
    body: Mapping[str, Any]  # the op and its fields


def stored(room: LoggedRoom) -> list[SignedRecord]:
    """Every entry in the room's log."""
    return [r for h in room.log.hashes() if (r := room.log.get(h)) is not None]


def _own_last_join(room: LoggedRoom, author: str) -> str | None:
    """The last placed join request by `author`, if any."""
    ours = {r.hash for r in stored(room) if r.author == author and r.body["op"] in JOIN_OPS}
    return room.view.latest(ours.__contains__) if ours else None


def _let_in_by(room: LoggedRoom, key: str) -> str | None:
    """The entry that made `key` a member this time (the last vote, a reinstate, the create)."""
    found = None
    for entry_hash in reversed(room.view.order):
        state = room.view.state_at(entry_hash)
        if state is None or key not in state.members:
            break
        found = entry_hash
    return found


def must_follow(room: LoggedRoom, draft: Unsigned) -> list[str]:
    """The placed entries a new one should be signed on top of, most important first.

    A join: its author's last kick or leave (the rules ask for it), then their earlier request,
    so the newer one stays the newer. A reinstate: the kick it undoes (the rules ask for it).
    An opt-in: the last mode down (the rules ask for it).
    Then everything a member signs: the entry that let its author in. A vote: the request it names.
    A change about a member: their admission, then the entry that completed it (a kick of someone
    it still waited for can, on a branch of its own).

    The author's own admission goes before the request. The two can be on separate branches (two
    people asked at once, and the first one in now votes on the second). A vote beside its request
    just waits for it, but one beside its author's admission is dropped if the request is ordered
    first, and whatever builds on the vote decides that: a kick of the person it let in would put
    the vote out, and so be refused itself.
    """
    author, op, fields = draft.author, draft.body["op"], draft.body
    state = room.view.current()
    cutoffs = state.cutoffs
    if op in JOIN_OPS:
        cutoff = cutoffs.get(author)
        needed = [cutoff.entry if cutoff else None, _own_last_join(room, author)]
    else:
        about = fields.get("member") or fields.get("to")
        cutoff = cutoffs.get(about) if op == "reinstate" else None
        now = room.view.current()
        is_new_owner = bool(now.owner_epoch) and author == now.owner
        needed = [
            cutoff.entry if cutoff else None,
            state.lowered if op == "opt_in" else None,
            # A former owner's entry counts only above the hand-over; that it made the author the
            # owner shows they were in, and the vote that let them in may be on another branch.
            now.owner_epoch,
            None if is_new_owner else _let_in_by(room, author),
            fields["request"] if op in VOTE_OPS else None,
            state.admitted.get(about) if about else None,
            _let_in_by(room, about) if about else None,
        ]
    return [h for h in needed if h is not None and room.view.is_placed(h)]


def _last_on_subject(room: LoggedRoom, draft: Unsigned) -> int:
    """Where the last placed entry about the same thing is (-1: none). A parent before it would
    make the draft a conflict (log/order/walk.py)."""
    subject = ROOM_RULES.subject(draft)
    if subject is None:
        return -1
    same = {
        r.hash
        for r in stored(room)
        if r.author != draft.author and ROOM_RULES.subject(r) == subject  # our own: seen by seq
    }
    last = room.view.latest(same.__contains__)
    at = room.view.position(last) if last else None
    return -1 if at is None else at


def pick_parent(room: LoggedRoom, draft: Unsigned) -> tuple[str, frozenset[str]]:
    """The parent for `draft`, and every other entry above the same things: the last placed entry
    above all of `must_follow`, or above as many of them, in their order, as share a branch; else
    the head, with every stored entry."""
    head = room.view.head
    assert head is not None  # the caller refused an empty log
    needed = must_follow(room, draft)
    if needed:
        graph, floor = LogGraph(stored(room)), _last_on_subject(room, draft)
        above = [graph.above(h) | {h} for h in needed]
        while above:
            shared = frozenset.intersection(*above)
            parent = room.view.latest(shared.__contains__)
            if parent is not None and (room.view.position(parent) or 0) >= floor:
                return parent, shared
            above.pop()
    return head, frozenset(room.log.hashes())
