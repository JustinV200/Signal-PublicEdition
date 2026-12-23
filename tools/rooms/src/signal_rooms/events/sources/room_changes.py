"""The room's mode changed, it ended, or it has a new owner.

Part of events/sources. Compared with the facts stored on the last pass.
"""

from signal_rooms.events.model import Found
from signal_rooms.events.sources.facts import RoomFacts


def room_changes(facts: RoomFacts) -> list[Found]:
    """A `warning` per changed fact; none on the room's first pass."""
    last, state = facts.last, facts.state
    if last is None:
        return []
    changes = (
        ("mode_changed", last.mode, state.mode),
        ("room_ended", last.ended, state.ended),
        ("owner_changed", last.owner, state.owner),
    )
    return [
        Found(
            f"room:{code}:{facts.head}",
            "warning",
            None,
            facts.now,
            {"code": code, "old": old, "new": new},
        )
        for code, old, new in changes
        if old != new
    ]
