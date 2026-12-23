"""Join requests as the members see them, and voting on them: approve, deny or override.

Part of membership/join/host. A request needs its voters (the owner and the members it came
after, less those who went out since) to approve, or one override from the owner, a manager or an
approve-joins holder.
The rules decide; this only reads the replayed state and signs the vote.
"""

from typing import Any

from signal_rooms.log.rules import can_override
from signal_rooms.log.rules.state import STATUS_PENDING
from signal_rooms.membership.entry_signer import EntryRefused, sign_and_append
from signal_rooms.membership.join.deps import JoinDeps, JoinError, open_room
from signal_rooms.membership.join.summary import person_maker

CHOICES = ("approve", "deny", "override")


def pending_requests(deps: JoinDeps, room_id: str) -> list[dict[str, Any]]:
    """The room's open join requests (the joiner isn't a member yet) as cards for the voters."""
    room = open_room(deps, room_id)
    who = person_maker(deps, room)
    own = deps.own_key
    with room.lock:
        state = room.view.current()
        open_ = [
            (h, r)
            for h, r in state.requests.items()
            if r.status == STATUS_PENDING and r.joiner not in state.members
        ]
        ops = {h: room.log.get(h).body["op"] for h, _ in open_}
    cards = []
    for request_hash, request in sorted(open_):
        waiting = sorted(request.voters - request.approvals)
        cards.append(
            {
                "request": request_hash,
                "joiner": who(request.joiner),
                "via": "code" if ops[request_hash] == "join_request" else "invite",
                "approved": [who(k) for k in sorted(request.approvals)],
                "waiting_on": [who(k) for k in waiting],
                "you_can_vote": own in request.voters and own not in request.approvals,
                "you_can_override": can_override(state, own),
            }
        )
    return cards


def vote(deps: JoinDeps, room_id: str, request: str, choice: str) -> dict[str, str]:
    """Sign our vote on `request`; returns `{"entry": hash}`.

    Raises:
        JoinError: `choice` isn't approve, deny or override, or the rules refuse the vote.
    """
    if choice not in CHOICES:
        raise JoinError(f"Vote {', '.join(CHOICES)}.")
    try:
        entry = sign_and_append(
            deps.engine, deps.identity, room_id, choice, {"request": request}, int(deps.clock())
        )
    except EntryRefused as error:
        raise JoinError(str(error)) from error
    return {"entry": entry}
