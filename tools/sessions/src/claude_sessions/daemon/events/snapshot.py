"""build_snapshot: the lines a new subscriber reads before live events.

First a "snapshot" line with the agent tree, then one "history" line per agent
with its recent messages and the part it is streaming now. Each agent gets its
own line so no single line nears the IPC line cap. A history line's seq is
the agent's newest sequence number, so the live events that follow carry
higher ones.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from claude_sessions.daemon.events.bus import EventBus
from claude_sessions.daemon.events.history import SNAPSHOT_MESSAGES


def build_snapshot(
    tree: dict[str, Any], saved_texts: Mapping[str, Sequence[str]], bus: EventBus
) -> list[dict[str, Any]]:
    """The snapshot lines for every agent.

    Args:
        tree: The agent tree (daemon.tree.build_tree).
        saved_texts: Each agent id's saved assistant texts (record.last_texts),
            shown for agents with no messages since the daemon started.
        bus: Supplies sequence numbers and the message history.

    Returns:
        The "snapshot" line, then one "history" line per agent.
    """
    lines = [{"type": "snapshot", "tree": tree}]
    for agent_id, texts in saved_texts.items():
        messages = bus.history.messages(agent_id) or _saved_messages(texts)
        private = {"private": True} if agent_id in bus.private_ids else {}
        named = {"named": True} if agent_id in bus.named_ids else {}
        lines.append(
            {
                **private,
                **named,
                "type": "history",
                "agent": agent_id,
                "seq": bus.last_seq(agent_id),
                "messages": messages,
                "streaming": bus.history.streaming(agent_id),
            }
        )
    return lines


def _saved_messages(texts: Sequence[str]) -> list[dict[str, Any]]:
    """Saved texts in the history's message shape; their message ids weren't kept."""
    return [
        {"message_id": None, "part": 0, "text": text, "interrupted": False}
        for text in texts[-SNAPSHOT_MESSAGES:]
    ]
