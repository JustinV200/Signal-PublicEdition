"""/stop, /context and /cost: what this PC's owner can do about the room agent's runs.

Part of agent/owner/. A stop is an item signed by us, and only counts for asks we signed; our own
runner sees it on its next tick, another member's after a sync.
"""

from typing import TYPE_CHECKING

from signal_rooms.agent.offer import AgentRefused
from signal_rooms.agent.rules import NO_AGENT
from signal_rooms.chat import over, stop_fields

if TYPE_CHECKING:
    from signal_rooms.agent.service import RoomAgent

NOT_YOURS = "You can only stop your own asks."
NOTHING_TO_STOP = "You have no ask to stop."
NO_RUN_YET = "No run on this PC yet."


def _check_has_agent(agent: "RoomAgent", room_id: str) -> None:
    if agent.room(room_id).own_mode() == "chat_only":
        raise AgentRefused(NO_AGENT)


def stop_asks(agent: "RoomAgent", room_id: str, ask: str | None) -> dict:
    """Stop `ask`, or every ask of ours that isn't over; {"stopped": [ask hash]}.

    Raises:
        AgentRefused: not ours, nothing to stop, or we can't post.
    """
    _check_has_agent(agent, room_id)
    agent.check_can_post(agent.room(room_id), "agent")
    port = agent.runner(room_id).port
    thread = port.agent_thread()
    ours = [m.hash for m in thread if m.kind == "ask" and m.author == agent.own_key]
    if ask is not None and ask not in ours:
        raise AgentRefused(NOT_YOURS)
    ended = over(thread)
    stopped = [h for h in ours if h not in ended and ask in (None, h)]
    if not stopped:
        raise AgentRefused(NOTHING_TO_STOP)
    for each in stopped:
        port.post("agent", stop_fields(each))
    return {"stopped": stopped}


def info(agent: "RoomAgent", room_id: str, what: str) -> dict:
    """{"text"}: how full the last run here was (`context`), or what the room cost here (`cost`)."""
    _check_has_agent(agent, room_id)
    if what == "context":
        pct = agent.runner(room_id).state.thread_pct
        if pct is None:
            return {"text": NO_RUN_YET}
        used = f"The last run on this PC used {pct}% of the room history it can take."
        return {"text": f"{used} Use /compact to shrink it."}
    own, others, runs = agent.sessions.cost(room_id)
    return {
        "text": f"This PC's room agent has cost ${own + others:.2f} here: ${own:.2f} for your "
        f"asks, ${others:.2f} for other members ({runs} runs)."
    }
