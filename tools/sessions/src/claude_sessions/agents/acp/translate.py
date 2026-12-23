"""ACP session updates -> Signal's events.

Text chunks stream as TextDelta and are given whole (AssistantText) when a tool call starts
or the prompt ends. A tool call is reported once, when it starts running or ends: its pending
form can hold only part of the input (OpenCode's shell call has the folder, not the command).
"""

from collections.abc import Mapping

from claude_sessions.agents.events import (
    AgentEvent,
    AssistantText,
    ContextUsage,
    TextDelta,
    ToolUse,
)

_STARTED = ("in_progress", "completed", "failed")


class Translator:
    """One session's updates, in order."""

    def __init__(self) -> None:
        self._chunks: list[str] = []
        self._message_id = ""
        self._blocks = 0
        # Seen and not yet reported: id -> (name, latest input).
        self._calls: dict[str, tuple[str, Mapping]] = {}
        self._reported: set[str] = set()

    def new_prompt(self) -> None:
        """A prompt goes out: a server may use an earlier prompt's call ids again."""
        self._calls.clear()
        self._reported.clear()

    def events(self, update: Mapping) -> list[AgentEvent]:
        """The events one update stands for; an unknown or malformed one gives none."""
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            return self._chunk(update)
        if kind in ("tool_call", "tool_call_update"):
            return self._tool(update)
        return []

    def flush(self) -> list[AgentEvent]:
        """The text block still open, whole."""
        text, self._chunks = "".join(self._chunks), []
        return [AssistantText(text, self._message_id)] if text.strip() else []

    def _chunk(self, update: Mapping) -> list[AgentEvent]:
        content = update.get("content")
        text = content.get("text") if isinstance(content, Mapping) else None
        if not isinstance(text, str) or not text:
            return []
        given = update.get("messageId")
        done: list[AgentEvent] = []
        if self._chunks and isinstance(given, str) and given != self._message_id:
            done = self.flush()
        if not self._chunks:
            self._blocks += 1
            self._message_id = given if isinstance(given, str) else f"text-{self._blocks}"
        self._chunks.append(text)
        return [*done, TextDelta(self._message_id, text)]

    def _tool(self, update: Mapping) -> list[AgentEvent]:
        call_id = update.get("toolCallId")
        if not isinstance(call_id, str) or call_id in self._reported:
            return []
        done: list[AgentEvent] = []
        if call_id not in self._calls:
            done = self.flush()
        name, tool_input = self._calls.get(call_id, ("", {}))
        # A later update has no name, and its title is what the call does (the command).
        given_name = update.get("name") or name or update.get("title")
        name = given_name if isinstance(given_name, str) else name
        given = update.get("rawInput")
        tool_input = given if isinstance(given, Mapping) and given else tool_input
        self._calls[call_id] = (name, tool_input)
        if update.get("status") not in _STARTED:
            return done
        self._reported.add(call_id)
        del self._calls[call_id]
        return [*done, ToolUse(call_id, name or "tool", tool_input)]


def context_usage(update: Mapping) -> ContextUsage | None:
    """A usage_update's figures, or None when the update is anything else."""
    used, size = update.get("used"), update.get("size")
    if update.get("sessionUpdate") != "usage_update":
        return None
    if type(used) is not int or type(size) is not int or used < 0 or size <= 0:
        return None
    return ContextUsage(used, size)
