"""Which join requests are still live, and whose yes they wait for. The one place that closes them.

The rule: a person has at most one live request, and it stays live only until something newer
happens to their membership, whichever comes first: a newer request, an admission, a reinstate, a
kick or a leave. Votes on a closed request do nothing.

A request waits only for people who are still in: a voter who is kicked or leaves is taken off it,
and if everyone else has said yes, that lets the joiner in. Otherwise a late or back-dated kick or
leave of one voter, ordered before their vote, would undo an admission others have built on. A new
owner takes the place of one who hadn't said yes.

`RoomRules.apply` runs these after every op, so no op has to remember it.
"Newer" means later in the replayed order, never by clock.
"""

from dataclasses import replace

from signal_rooms.log.rules.ops.member_edit import admit
from signal_rooms.log.rules.state import (
    CLOSED_BY_MEMBERSHIP,
    CLOSED_BY_REQUEST,
    STATUS_ADMITTED,
    STATUS_DENIED,
    STATUS_PENDING,
    RoomState,
)


def close_stale_requests(before: RoomState, after: RoomState) -> RoomState:
    """`after` (the state one op made of `before`) with every request that is no longer live closed.

    A request may stay pending only while its joiner isn't a member and has sent no newer one.
    That covers a kick and a leave too: both need a member, and becoming one closed the request.
    The request that let someone in is `admitted`, not pending, so it keeps that status.
    """
    if after.requests is before.requests and after.members is before.members:
        return after  # applies build new mappings, so the same ones mean nothing to close
    # Requests keep the order they were placed in, so the last one per joiner is the newest.
    newest = {request.joiner: h for h, request in after.requests.items()}
    closed = {}
    for h, request in after.requests.items():
        if request.status != STATUS_PENDING:
            continue
        if request.joiner in after.members:
            closed[h] = replace(request, status=STATUS_DENIED, closed_by=CLOSED_BY_MEMBERSHIP)
        elif newest[request.joiner] != h:
            closed[h] = replace(request, status=STATUS_DENIED, closed_by=CLOSED_BY_REQUEST)
    return replace(after, requests={**after.requests, **closed}) if closed else after


def ask_new_owner(before: RoomState, after: RoomState) -> RoomState:
    """`after` with the new owner asked wherever the old one hadn't said yes yet: else the old one
    going out would let in someone no owner approved."""
    old, new = before.owner, after.owner
    if old == new or not old or not new:
        return after
    asked = {
        h: replace(r, voters=r.voters | {new})
        for h, r in after.requests.items()
        if r.status == STATUS_PENDING and old in r.voters - r.approvals
    }
    return replace(after, requests={**after.requests, **asked}) if asked else after


def drop_lost_voters(before: RoomState, after: RoomState) -> RoomState:
    """`after` with everyone an op put out taken off the pending requests, and the requests nobody
    is left to approve let in. One with no yes left stays open: only an override admits it."""
    out = before.members.keys() - after.members.keys()
    if not out:
        return after
    for h, request in after.requests.items():
        if request.status != STATUS_PENDING or not request.voters & out:
            continue
        voters, approvals = request.voters - out, request.approvals - out
        is_done = bool(approvals) and approvals == voters
        status = STATUS_ADMITTED if is_done else STATUS_PENDING
        done = replace(request, voters=voters, approvals=approvals, status=status)
        after = replace(after, requests={**after.requests, h: done})
        if is_done:
            after = admit(after, done.joiner, h, done.endpoint, done.mode)
    return after
