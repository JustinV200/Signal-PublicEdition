"""ClaudeTranslator: claude-agent-sdk messages -> the agent-neutral events (agents.events).

Pure logic with no I/O. One translator per session, because two things need
memory across messages: a streamed text delta doesn't name its API message
(only the stream's message_start does), and the context window is only
reported in the turn's result while token counts come with each reply.
Thinking and tool results are dropped for now; the task_* notices become
SubagentStatus, and the rate-limit event becomes PlanUsage (account-wide plan windows).
"""

from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    Message,
    RateLimitEvent,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    TextBlock,
    ToolUseBlock,
)

from claude_sessions.agents.events import (
    AgentEvent,
    AssistantText,
    Compacted,
    ContextUsage,
    PlanUsage,
    SessionIdentified,
    SubagentEvent,
    SubagentStatus,
    TextDelta,
    ToolUse,
    TurnEnded,
)

INIT_SUBTYPE = "init"
COMPACT_BOUNDARY_SUBTYPE = "compact_boundary"
TASK_RUNNING_SUBTYPES = ("task_started", "task_progress")
TASK_ENDED_SUBTYPE = "task_notification"
RUNNING_STATUS = "running"
SUCCESS_SUBTYPE = "success"
# The plan windows the usage tool tracks from the stream.
PLAN_WINDOWS = ("five_hour", "seven_day")
# Usage fields that together are the tokens in context after a reply.
CONTEXT_USAGE_KEYS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


class ClaudeTranslator:
    """Translates one session's SDK messages, in order."""

    def __init__(self) -> None:
        """Start with no streamed message and no usage seen."""
        self._streaming_message_id: str | None = None
        # The main agent's model and context tokens from its latest reply.
        self._model: str | None = None
        self._context_tokens: int | None = None

    def translate(self, message: Message) -> list[AgentEvent]:
        """Translate one SDK message into zero or more events.

        Args:
            message: Any message from ClaudeSDKClient.receive_messages().

        Returns:
            The events, in the order they happened ([] for dropped messages).
        """
        if isinstance(message, StreamEvent):
            return self._stream_event(message)
        if isinstance(message, AssistantMessage):
            return self._assistant(message)
        if isinstance(message, ResultMessage):
            return [*self._context_usage(message), _turn_ended(message)]
        if isinstance(message, SystemMessage):
            return _system(message)
        if isinstance(message, RateLimitEvent):
            return _plan_usage(message)
        return []

    def _stream_event(self, message: StreamEvent) -> list[AgentEvent]:
        """A main-agent text delta; subagents never stream (sdk-capabilities item 2a)."""
        event = message.event
        if event.get("type") == "message_start":
            self._streaming_message_id = event.get("message", {}).get("id")
        if message.parent_tool_use_id is not None or self._streaming_message_id is None:
            return []
        delta = event.get("delta", {})
        if event.get("type") != "content_block_delta" or delta.get("type") != "text_delta":
            return []
        return [TextDelta(self._streaming_message_id, delta.get("text", ""))]

    def _assistant(self, message: AssistantMessage) -> list[AgentEvent]:
        """Text blocks and tool calls; a parent_tool_use_id means a subagent wrote it."""
        events: list[AgentEvent] = []
        for block in message.content:
            if isinstance(block, TextBlock) and block.text.strip():
                events.append(AssistantText(block.text, message.message_id))
            elif isinstance(block, ToolUseBlock):
                events.append(ToolUse(block.id, block.name, block.input))
        parent = message.parent_tool_use_id
        if parent is not None:
            return [SubagentEvent(parent, event) for event in events]
        self._model = message.model
        if message.usage:
            self._context_tokens = sum(int(message.usage.get(key, 0)) for key in CONTEXT_USAGE_KEYS)
        return events

    def _context_usage(self, result: ResultMessage) -> list[AgentEvent]:
        """ContextUsage for the turn, once both the tokens and the window are known."""
        model_usage: dict[str, Any] = (result.model_usage or {}).get(self._model or "", {})
        window = model_usage.get("contextWindow")
        tokens, self._context_tokens = self._context_tokens, None
        if tokens is None or not isinstance(window, int):
            return []
        return [ContextUsage(tokens, window)]


def _plan_usage(message: RateLimitEvent) -> list[AgentEvent]:
    """The plan windows in a rate-limit event, or [] when it carries none.

    shortcut: `unifiedWindows` is marked @internal in the CLI, so it may change. This
    translator is the only place that maps the event; it feeds the format that
    tools/usage/src/usage/readings/rate_limits.py::_read_stream reads (not imported:
    tools stay standalone). unifiedWindows first, then the top-level single window.
    """
    info = message.rate_limit_info.raw
    named: dict[str, object] = {}
    unified = info.get("unifiedWindows")
    if isinstance(unified, dict):
        named = {name: unified.get(name) for name in PLAN_WINDOWS}
    elif info.get("rateLimitType") in PLAN_WINDOWS:
        named = {info["rateLimitType"]: info}
    windows: dict[str, tuple[float, int]] = {}
    for name, window in named.items():
        used, resets_at = _number(window, "utilization"), _number(window, "resetsAt")
        if used is not None and resets_at is not None:
            windows[name] = (used, int(resets_at))
    return [PlanUsage(windows)] if windows else []


def _number(window: object, key: str) -> float | None:
    """window[key] when it is a real number (not a bool), else None."""
    value = window.get(key) if isinstance(window, dict) else None
    return None if isinstance(value, bool) or not isinstance(value, int | float) else value


def _system(message: SystemMessage) -> list[AgentEvent]:
    """The session id from init, and compaction boundaries."""
    if message.subtype == INIT_SUBTYPE:
        session_id = message.data.get("session_id")
        if isinstance(session_id, str) and session_id:
            return [SessionIdentified(session_id)]
    if message.subtype in (*TASK_RUNNING_SUBTYPES, TASK_ENDED_SUBTYPE):
        return _subagent_status(message)
    if message.subtype == COMPACT_BOUNDARY_SUBTYPE:
        metadata = message.data.get("compact_metadata", {})
        return [
            Compacted(
                metadata.get("trigger", "auto"),
                metadata.get("pre_tokens"),
                metadata.get("post_tokens"),
            )
        ]
    return []


def _subagent_status(message: SystemMessage) -> list[AgentEvent]:
    """A subagent's task notice: running with a progress line, or how it ended."""
    data = message.data
    tool_use_id = data.get("tool_use_id")
    if not isinstance(tool_use_id, str):
        return []
    if message.subtype == TASK_ENDED_SUBTYPE:
        return [SubagentStatus(tool_use_id, str(data.get("status", "")), data.get("summary") or "")]
    return [SubagentStatus(tool_use_id, RUNNING_STATUS, data.get("description") or "")]


def _turn_ended(result: ResultMessage) -> TurnEnded:
    """Summarise a result, treating any non-success subtype as a failed turn."""
    is_error = result.is_error or result.subtype != SUCCESS_SUBTYPE
    return TurnEnded(
        session_id=result.session_id,
        final_text=result.result or "",
        is_error=is_error,
        error_detail=_error_detail(result) if is_error else None,
        session_total_cost_usd=result.total_cost_usd,
    )


def _error_detail(result: ResultMessage) -> str:
    """The most specific failure reason the result carries."""
    if result.errors:
        return "; ".join(result.errors)
    if result.result:
        return result.result
    return result.terminal_reason or result.subtype
