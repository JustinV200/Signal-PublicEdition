"""Pending join requests and kicks, from the log.

Part of events/sources. A cut-off is also made by a leave or a key rotation, so only entries
whose op is `kick` count.
"""

from signal_rooms.events.model import Found
from signal_rooms.events.sources.facts import RoomFacts
from signal_rooms.log.rules.state import STATUS_PENDING


def members(facts: RoomFacts) -> list[Found]:
    """A `join_request` per pending joiner that isn't us, and a `kick` per kicked key."""
    return [*_requests(facts), *_kicks(facts)]


def _requests(facts: RoomFacts) -> list[Found]:
    found = []
    for request, pending in facts.state.requests.items():
        if pending.status != STATUS_PENDING or pending.joiner == facts.own_key:
            continue
        entry = facts.entry_of(request)
        if entry is not None:
            data = {"request": request, "name": entry.body.get("name", "")}
            key = f"join:{request}"
            found.append(Found(key, "join_request", pending.joiner, entry.body["ts"], data))
    return found


def _kicks(facts: RoomFacts) -> list[Found]:
    found = []
    for member, cutoff in facts.state.cutoffs.items():
        entry = facts.entry_of(cutoff.entry)
        if entry is None or entry.body["op"] != "kick":
            continue
        data = {"by": entry.author, "is_me": member == facts.own_key}
        found.append(Found(f"kick:{entry.hash}", "kick", member, entry.body["ts"], data))
    return found
