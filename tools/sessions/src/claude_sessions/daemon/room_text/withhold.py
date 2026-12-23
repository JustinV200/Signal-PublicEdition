"""What an unmarked reader doesn't see of a marked agent.

It fails closed: of a hidden agent only the keys listed here stay, so a text
field added later is left out by itself. daemon.dispatch runs it on every reply
to a request that names a sender.
"""

from collections.abc import Mapping
from typing import Any

from claude_sessions.daemon.private.hide import is_private, private_view
from claude_sessions.daemon.room_mark import Cause
from claude_sessions.daemon.room_text.rules import find_sender, spreads
from claude_sessions.daemon.session import ManagedSession, name_is_room_text

WITHHELD = (
    "This agent has read room text, so what it wrote isn't shown. The owner can read it on the "
    "console. Don't open it unless the owner asks."
)
SAFE_KEYS = frozenset(
    {
        "id", "agent", "role", "parent", "state", "is_live", "claude_session_id",
        "room_mark", "name_is_room_text", "cost_usd", "created_at", "updated_at",
        "permission_mode", "turn_id", "queued", "queued_count", "waits_turn", "scratch", "ctx_pct",
        "compaction_count", "progress_pct", "pinned", "pinned_at", "needs_owner_at",
        "last_interaction_at", "last_message_at", "unread", "activity", "idle_since",
        "item_id", "since", "next_check", "next_check_at",
    }
)  # fmt: skip
# Written by whoever created the agent, never by the agent itself.
SAFE_IF_MARKED_LATER = frozenset(
    {"name", "repo", "repo_path", "worktree", "branch", "model", "source", "model_label"}
)


def is_hidden_from(sessions: Mapping[str, ManagedSession], sender: str, agent_id: str) -> bool:
    """Whether what this agent wrote is withheld from the sender.

    Args:
        sessions: Sessions keyed by managed id.
        sender: The reader's id; "main" means main. One with no record can't be marked,
            so everything marked is withheld from it.
        agent_id: The agent being shown.
    """
    shown = sessions.get(agent_id)
    if not spreads(shown):
        return False
    reader = find_sender(sessions, sender)
    return reader is not shown and not spreads(reader)


def withhold(sessions: Mapping[str, ManagedSession], sender: str, reply: Any) -> Any:
    """The reply with every hidden agent cut down to its safe keys.

    Args:
        sessions: Sessions keyed by managed id.
        sender: Who asked.
        reply: An op's JSON-ready result.
    """
    if isinstance(reply, list):
        return [withhold(sessions, sender, item) for item in reply]
    if not isinstance(reply, dict):
        return reply
    agent_id = _agent_of(sessions, reply)
    # Before the marks: no reader but the console is shown a private agent.
    if agent_id is not None and is_private(sessions, agent_id):
        return private_view(reply)
    if agent_id is not None and _is_hidden(sessions, sender, agent_id, reply):
        return _cut(sessions.get(agent_id), reply)
    return {key: withhold(sessions, sender, value) for key, value in reply.items()}


def _agent_of(sessions: Mapping[str, ManagedSession], node: dict) -> str | None:
    """The agent a dict is, or belongs to; None for any other dict.

    A dict with room_mark, or whose id is a known agent's, is an agent (so a view
    that forgets the mark is still caught); one with `agent` belongs to that agent.
    """
    own_id = node.get("id")
    if isinstance(own_id, str) and ("room_mark" in node or own_id in sessions):
        return own_id
    owner = node.get("agent")
    return owner if isinstance(owner, str) else None


def _is_hidden(
    sessions: Mapping[str, ManagedSession], sender: str, agent_id: str, node: dict
) -> bool:
    if agent_id in sessions:
        return is_hidden_from(sessions, sender, agent_id)
    # Its record is gone, so go by what the reply says about it.
    mark = node.get("room_mark")
    if "room_mark" not in node or mark is None:
        return False
    is_weak = isinstance(mark, dict) and mark.get("cause") == Cause.UNKNOWN_HISTORY.value
    return not is_weak and not spreads(find_sender(sessions, sender))


def _cut(session: ManagedSession | None, node: dict) -> dict:
    """The safe keys of a hidden agent's dict. One without a record counts as marked from birth."""
    safe = SAFE_KEYS
    if session is not None and not name_is_room_text(session.record):
        safe = safe | SAFE_IF_MARKED_LATER
    kept = {
        key: value
        for key, value in node.items()
        if key in safe
        and (key == "room_mark" or value is None or isinstance(value, str | int | float))
    }
    return {**kept, "withheld": WITHHELD}
