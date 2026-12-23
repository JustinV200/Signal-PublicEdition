"""What a room run is: its spec, the lanes it counts in, and the states it reads as.

Part of daemon/rooms. A run is one agent, one prompt and one answer, under an id the caller
chose (uuid4 as 32 lowercase hex). RoomRuns (runs.py) starts each id at most once, ever.
"""

from dataclasses import dataclass

from claude_sessions.daemon.session import AgentRole
from claude_sessions.roles import RoomPolicy

WORKING, ASKING = "working", "asking"
DONE, FAILED, STOPPED = "done", "failed", "stopped"
UNKNOWN = "unknown"
# Nothing started, and the id is free to start again.
FULL, PAUSED = "full", "paused"

MIN_RUN_S, MAX_RUN_S = 60, 1800
# The most a run's timer stands still while its agent waits for an answer, over the whole run.
MAX_PAUSED_S = 900.0

TOO_MANY_WORDS = "too many room requests running; try again soon"
TIMED_OUT_WORDS = "timed out"
INTERRUPTED_WORDS = "interrupted"


@dataclass(frozen=True)
class Lane:
    """One lane's role and limits.

    Attributes:
        role: The agent role its runs have.
        max_live: Runs alive at once.
        max_per_room: Of those, how many may be one room's (None: no separate limit).
    """

    role: AgentRole
    max_live: int
    max_per_room: int | None = None


LANES = {
    "own": Lane(AgentRole.ROOM_AGENT, 4),  # The owner's asks.
    "others": Lane(AgentRole.ROOM_AGENT, 4),  # Other members' asks.
    "request": Lane(AgentRole.ROOM_REQUEST, 4, 2),
    "read_only": Lane(AgentRole.ROOM_REQUEST, 4, 2),
}


@dataclass(frozen=True)
class RunSpec:
    """One run to start.

    Attributes:
        run: The caller's id for it (roles.RUN_ID_PATTERN).
        lane: A key of LANES.
        policy: What it may call. An empty folder means a fresh empty one is made for it.
        text: The prompt's member text (rooms frames an ask; a request is framed here).
        model: A model name (capped like any launch), or None.
        max_s: Seconds it may take, counted from the start call.
        from_member: The asking member's identity key, for the request lanes.
    """

    run: str
    lane: str
    policy: RoomPolicy
    text: str
    model: str | None
    max_s: int
    from_member: str | None = None
