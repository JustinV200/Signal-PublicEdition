"""AgentPublisher: turns one agent's AgentEvents into bus events, stamped with its turn id.

One per managed session. The session calls start_turn() for each prompt it
sends, so every event of that turn carries the same turn id; events of a turn
the agent starts by itself carry None. Text is tracked in parts: a TextDelta
grows the current part and the whole AssistantText for the same part replaces
it. When a turn fails or is stopped mid-reply, the unfinished part is
published again whole, with what text it had, marked interrupted (spec 7.16).
"""

import uuid
from dataclasses import asdict
from typing import Any

from signal_hub_notify import HubNote

from claude_sessions.agents import (
    AgentEvent,
    AssistantText,
    Compacted,
    ContextUsage,
    SubagentEvent,
    SubagentStatus,
    TextDelta,
    ToolUse,
    TurnEnded,
)
from claude_sessions.daemon.events.bus import EventBus

TURN_ID_PREFIX = "t-"
TURN_ID_HEX_CHARS = 8
PERCENT = 100
CTX_PCT_DECIMALS = 1


def new_turn_id() -> str:
    """A fresh turn id, e.g. "t-1a2b3c4d"."""
    return f"{TURN_ID_PREFIX}{uuid.uuid4().hex[:TURN_ID_HEX_CHARS]}"


class AgentPublisher:
    """Publishes one agent's events to the bus.

    Attributes:
        turn_id: The turn of the prompt being answered, or None.
    """

    def __init__(self, bus: EventBus, agent_id: str) -> None:
        """Publish for agent_id on bus; no turn yet.

        Args:
            bus: Where events go.
            agent_id: The managed id every event carries.
        """
        self._bus = bus
        self._agent_id = agent_id
        self.turn_id: str | None = None
        self._reset_reply()

    def start_turn(self, turn_id: str | None = None) -> str:
        """Begin a prompted turn and return its id.

        Args:
            turn_id: The id the prompt was given when sent (a queued prompt's), or
                None for a new one.
        """
        self.turn_id = turn_id or new_turn_id()
        self._reset_reply()
        return self.turn_id

    def end_turn(self) -> None:
        """The turn ended: later events belong to no prompt until start_turn."""
        self.turn_id = None
        self._reset_reply()

    def interrupt(self) -> None:
        """The reply was cut off (stop, crash): republish the open part as interrupted.

        Does nothing when no part is open. The turn id stays set, so the
        session's following state event still belongs to the turn; the session
        calls end_turn() after it.
        """
        if self._text:
            self._emit("message", self._part_fields(self._text, is_interrupted=True))
        self._text = ""  # Published once; a second interrupt has nothing left to cut off.

    def publish(self, event: AgentEvent) -> None:
        """Publish what the event shows; session ids aren't published.

        A failed TurnEnded republishes the unfinished text part as interrupted;
        the session's state event then reports the failure itself.
        """
        if isinstance(event, TextDelta):
            self._delta(event)
        elif isinstance(event, AssistantText):
            self._emit("message", self._whole(event))
        elif isinstance(event, ToolUse):
            self._text = ""  # Text before a tool call was finished, not interrupted.
            self._emit("tool_use", _tool_use(event))
        elif isinstance(event, SubagentEvent):
            self._emit("subagent", _subagent(event))
        elif isinstance(event, SubagentStatus):
            self._emit("subagent_status", asdict(event))
        elif isinstance(event, ContextUsage):
            self._emit("ctx", _ctx(event))
        elif isinstance(event, Compacted):
            self._emit("compacted", asdict(event))
        elif isinstance(event, TurnEnded):
            if event.is_error:
                self.interrupt()
            self._text = ""  # The turn is over, so nothing is left open to cut off.

    def state(self, state: str, error: str | None) -> None:
        """Publish a state change ("idle", "working", ...) with the error, if any."""
        self._emit("state", {"state": state, "error": error})

    def note(self, note: HubNote) -> None:
        """Publish a voice note the session sent to the hub."""
        self._emit("note", {"text": note.text, "priority": note.priority})

    def dropped(self, turn_ids: list[str], reason: str) -> None:
        """Publish queued prompts that will never be sent, and why ("stopped", ...)."""
        self._emit("dropped", {"turn_ids": turn_ids, "reason": reason})

    def _delta(self, event: TextDelta) -> None:
        """Grow the current part, or start the next one after a whole part."""
        self._enter_part(event.message_id)
        self._text += event.text
        payload = {"message_id": event.message_id, "part": self._part, "text": event.text}
        self._emit("delta", payload)

    def _whole(self, event: AssistantText) -> dict[str, Any]:
        """Close the current part with its whole text (it replaces the part's deltas)."""
        self._enter_part(event.message_id)
        self._text, self._is_part_whole = event.text, True
        return self._part_fields(event.text, is_interrupted=False)

    def _enter_part(self, message_id: str | None) -> None:
        """Move to the part new text belongs to: the open one, the next, or a new message's 0."""
        if message_id != self._message_id:
            self._message_id, self._part, self._text, self._is_part_whole = message_id, 0, "", False
        elif self._is_part_whole:
            self._part, self._text, self._is_part_whole = self._part + 1, "", False

    def _part_fields(self, text: str, is_interrupted: bool) -> dict[str, Any]:
        """A message event's fields for the current part."""
        return {
            "message_id": self._message_id,
            "part": self._part,
            "text": text,
            "interrupted": is_interrupted,
        }

    def _reset_reply(self) -> None:
        """Forget the current text part (a new turn starts fresh)."""
        self._message_id: str | None = None
        self._part = -1
        # The text of the newest part since the last tool call; "" when nothing could be cut off.
        self._text = ""
        self._is_part_whole = True

    def _emit(self, kind: str, payload: dict[str, Any]) -> None:
        """Publish one event for this agent and turn."""
        self._bus.publish(self._agent_id, self.turn_id, kind, payload)


def _tool_use(event: ToolUse) -> dict[str, Any]:
    """A tool call's fields."""
    return {"tool_use_id": event.tool_use_id, "name": event.name, "input": dict(event.input)}


def _subagent(event: SubagentEvent) -> dict[str, Any]:
    """A subagent's message or tool call, under the parent's tool call that started it."""
    inner = event.inner
    if isinstance(inner, ToolUse):
        detail = {"type": "tool_use", **_tool_use(inner)}
    else:
        detail = {"type": "message", "message_id": inner.message_id, "text": inner.text}
    return {"parent_tool_use_id": event.parent_tool_use_id, "event": detail}


def context_pct(tokens: int, window: int) -> float | None:
    """How full the context window is, in percent to one decimal.

    Args:
        tokens: Tokens in context.
        window: The window's size in tokens.

    Returns:
        The percentage, or None when the window size is unknown (0).
    """
    return round(tokens * PERCENT / window, CTX_PCT_DECIMALS) if window else None


def _ctx(event: ContextUsage) -> dict[str, Any]:
    """Context use in tokens and percent of the window."""
    return {
        "tokens": event.tokens,
        "window": event.window,
        "pct": context_pct(event.tokens, event.window),
    }
