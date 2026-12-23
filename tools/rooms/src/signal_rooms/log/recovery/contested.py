"""Whether a room is over because its recovery code was used twice, side by side.

Part of log/recovery. Neither use counts then, so everything the new owner did is undone: a kicked
former owner would be a member again and get new posts. So the room ends for everyone instead.
"""

from signal_rooms.log.order import LogGraph
from signal_rooms.log.recovery.spent import standing_uses


def is_contested(graph: LogGraph, code: str) -> bool:
    """True iff two uses of `code` stand side by side."""
    return len(standing_uses(graph, code)) > 1
