"""MessageHistory: what a new subscriber's snapshot shows of each agent's recent replies.

The bus feeds it every event it publishes. Per agent it keeps the newest
whole messages and the text part still being streamed. A text part is keyed by
its API message id plus its part number (one API message can hold several text
blocks). A whole message replaces the deltas of its part, and an interrupted
re-send of a part replaces that part's message; nothing is ever appended twice.
Messages without an id (the agent reported none) never replace each other,
except by their own interrupted re-send, which always directly follows them.
"""

from collections import deque
from typing import Any

# Messages kept per agent for the snapshot.
SNAPSHOT_MESSAGES = 5
# Long messages are cut in the snapshot (the live event had them whole).
MAX_SNAPSHOT_TEXT_CHARS = 8000
TRUNCATED_MARK = "\n[… truncated]"


class MessageHistory:
    """Recent messages and the streaming part, per agent."""

    def __init__(self) -> None:
        """Start empty."""
        self._messages: dict[str, deque[dict[str, Any]]] = {}
        self._streaming: dict[str, dict[str, Any]] = {}

    def add(self, event: dict[str, Any]) -> None:
        """Take one published event into account; only delta, message and state matter.

        Args:
            event: An event as EventBus.publish stamped it.
        """
        agent_id, kind = event["agent"], event["type"]
        if kind == "delta":
            self._add_delta(agent_id, event)
        elif kind == "message":
            self._streaming.pop(agent_id, None)
            self._add_message(agent_id, event)
        elif kind == "state":
            # A state change means no part is mid-stream any more.
            self._streaming.pop(agent_id, None)

    def messages(self, agent_id: str) -> list[dict[str, Any]]:
        """The agent's newest messages, oldest first ([] when none were seen since start).

        Returns:
            Dicts with message_id, part, text (cut to MAX_SNAPSHOT_TEXT_CHARS) and interrupted.
        """
        return [_snapshot_message(event) for event in self._messages.get(agent_id, ())]

    def streaming(self, agent_id: str) -> dict[str, Any] | None:
        """The part being streamed now: {message_id, part, text (cut like messages)}, or None."""
        partial = self._streaming.get(agent_id)
        return {**partial, "text": _cut(partial["text"])} if partial is not None else None

    def forget(self, agent_id: str) -> None:
        """Drop a removed agent's messages and streaming part."""
        self._messages.pop(agent_id, None)
        self._streaming.pop(agent_id, None)

    def _add_delta(self, agent_id: str, event: dict[str, Any]) -> None:
        """Grow the streaming part, or start a new one when the delta's part differs."""
        key = (event["message_id"], event["part"])
        partial = self._streaming.get(agent_id)
        if partial is None or (partial["message_id"], partial["part"]) != key:
            partial = {"message_id": key[0], "part": key[1], "text": ""}
            self._streaming[agent_id] = partial
        partial["text"] += event["text"]

    def _add_message(self, agent_id: str, event: dict[str, Any]) -> None:
        """Keep a whole message, replacing an earlier one for the same part."""
        kept = self._messages.setdefault(agent_id, deque(maxlen=SNAPSHOT_MESSAGES))
        # Every id-less message keys as (None, n), so only an interrupted re-send replaces one.
        is_same_part = bool(kept) and _part_of(kept[-1]) == _part_of(event)
        if is_same_part and (event["message_id"] is not None or event["interrupted"]):
            kept[-1] = event
        else:
            kept.append(event)


def _part_of(event: dict[str, Any]) -> tuple[Any, Any]:
    """The (message_id, part) key of a message event."""
    return event["message_id"], event["part"]


def _snapshot_message(event: dict[str, Any]) -> dict[str, Any]:
    """A message event trimmed to what the snapshot shows."""
    return {
        "message_id": event["message_id"],
        "part": event["part"],
        "text": _cut(event["text"]),
        "interrupted": event["interrupted"],
    }


def _cut(text: str) -> str:
    """Text cut to MAX_SNAPSHOT_TEXT_CHARS, marked when it was cut."""
    if len(text) > MAX_SNAPSHOT_TEXT_CHARS:
        return text[:MAX_SNAPSHOT_TEXT_CHARS] + TRUNCATED_MARK
    return text
