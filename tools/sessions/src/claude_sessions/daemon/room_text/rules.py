"""Who gets marked by what: the rules for text going to an agent and for reading one.

Pure functions over the daemon's sessions. A mark that "spreads" is any but
unknown_history (daemon.room_mark).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from claude_sessions.daemon.adopt import ClaudeDirs, list_live_sessions
from claude_sessions.daemon.lookup import find_by_ref, find_main
from claude_sessions.daemon.room_mark import Cause, RoomMark, clean_room
from claude_sessions.daemon.session import AgentRole, ManagedSession, SessionError
from claude_sessions.ipc.sender import OUTSIDE_SENDER
from claude_sessions.roles import MAIN_ROLE

_OUTSIDE_UNREAD = (
    "An adopted session that has read room text is open, and Signal can't tell your sessions "
    "apart, so this can't go to main. Tell the owner in your reply, or they can close that "
    "session or type it to main on the console."
)

# What daemon.records gives its agents. A sender shaped like one is an agent, or was one.
_AGENT_ID = re.compile(r"s-[0-9a-f]{8}")

_MAIN_UNREAD = (
    "Main hasn't read room text, so this can't go to it. Put it in your reply, which the owner "
    "reads on the console. If you need the owner, call report_progress with needs_owner true."
)


@dataclass(frozen=True)
class TextOrigin:
    """Where a piece of text came from, as the request says.

    Attributes:
        room_text: The room (any text, even "") the caller says it came from, or None.
        sender: The id of the agent that sent it, or None (the console, a person).
    """

    room_text: str | None = None
    sender: str | None = None


def find_sender(
    sessions: Mapping[str, ManagedSession], sender: str | None
) -> ManagedSession | None:
    """The agent a sender names ("main" is main), or None."""
    if sender is None:
        return None
    if sender == MAIN_ROLE:
        return find_main(sessions.values())
    return sessions.get(sender)


def spreads(session: ManagedSession | None) -> bool:
    """Whether this agent has a mark that spreads."""
    mark = None if session is None else session.record.room_mark
    return mark is not None and mark.does_spread


def sender_mark(
    sessions: Mapping[str, ManagedSession], sender: str | None, now: float
) -> RoomMark | None:
    """The mark that text written by `sender` gives whoever gets it, or None.

    Two senders match no record and still count. "outside" is any Claude session the
    daemon didn't start, an adopted agent's own included, so while a live adopted agent
    is marked it stands for that agent. (For writing only: find_sender must not say so,
    or every outside session would be shown everything.) An agent id with no record was
    an agent's, removed since or never known: it counts as marked, room unknown.
    """
    if sender == OUTSIDE_SENDER:
        adopted = [s for s in sessions.values() if not s.can_control and s.is_live and spreads(s)]
        if not adopted:
            return _open_elsewhere(sessions, now)
        # All spread; one that knows its room says the most.
        return _from_agent(max(adopted, key=lambda s: s.record.room_mark.room is not None), now)
    writer = find_sender(sessions, sender)
    if writer is None:
        is_agent_id = sender is not None and _AGENT_ID.fullmatch(sender)
        return RoomMark(Cause.AGENT, via=sender, at=now) if is_agent_id else None
    return _from_agent(writer, now) if spreads(writer) else None


def _open_elsewhere(sessions: Mapping[str, ManagedSession], now: float) -> RoomMark | None:
    """The mark of a marked agent that isn't live (stopped, or from before a restart) but
    whose conversation some process still has open, or None."""
    idle = {
        s.record.claude_session_id: s for s in sessions.values() if not s.is_live and spreads(s)
    }
    if not idle:  # Only then read Claude's registry.
        return None
    for entry in list_live_sessions(ClaudeDirs.default().sessions_dir):
        if entry.session_id in idle:
            return _from_agent(idle[entry.session_id], now)
    return None


def incoming_mark(
    sessions: Mapping[str, ManagedSession],
    origin: TextOrigin,
    now: float,
    *,
    is_new: bool = False,
) -> RoomMark | None:
    """The mark text gives the agent it goes to, or None.

    Args:
        sessions: Sessions keyed by managed id.
        origin: What the request says about the text.
        now: The current time (epoch s).
        is_new: The agent is being created, so a marked main marks it whoever asks.
    """
    if origin.room_text is not None:
        return RoomMark(Cause.ROOM_TEXT, clean_room(origin.room_text), at=now)
    mark = sender_mark(sessions, origin.sender, now)
    if mark is not None:
        return mark
    main = find_main(sessions.values()) if is_new else None
    return _from_agent(main, now) if spreads(main) else None


def read_mark(
    sessions: Mapping[str, ManagedSession], reader_id: str, shown_id: str, now: float
) -> RoomMark | None:
    """The mark reading another agent's text gives the reader, or None."""
    shown = sessions.get(shown_id)
    if not spreads(shown) or shown is find_sender(sessions, reader_id):
        return None
    return _from_agent(shown, now)


def refuse_to_main(
    sessions: Mapping[str, ManagedSession], sender: str | None, target_ref: str
) -> None:
    """A marked agent can't mark main by writing to it. A request with no sender passes.

    Raises:
        SessionError: The sender is marked, isn't main, and the target is an unmarked main.
    """
    if sender_mark(sessions, sender, 0.0) is None:
        return
    writer = find_sender(sessions, sender)
    if writer is not None and writer.record.role is AgentRole.MAIN:
        return
    target = find_by_ref(sessions, target_ref)
    if target is not None and target.record.role is AgentRole.MAIN and not spreads(target):
        raise SessionError(_OUTSIDE_UNREAD if sender == OUTSIDE_SENDER else _MAIN_UNREAD)


def _from_agent(agent: ManagedSession, now: float) -> RoomMark:
    return RoomMark(Cause.AGENT, agent.record.room_mark.room, via=agent.record.id, at=now)
