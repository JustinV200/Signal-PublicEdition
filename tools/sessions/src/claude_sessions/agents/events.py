"""The agent-neutral events every adapter emits, which the daemon's session logic reacts to.

Each adapter (agents/claude/ is the first) turns its agent's own output into
these, so the daemon never sees an SDK or CLI type. Events from a subagent
arrive wrapped in SubagentEvent; everything else belongs to the main agent.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TextDelta:
    """A streamed piece of a reply that is still being written.

    The whole AssistantText with the same message_id replaces the deltas
    when it arrives; a renderer must not append it to them.

    Attributes:
        message_id: The model message the text belongs to.
        text: The new piece.
    """

    message_id: str
    text: str


@dataclass(frozen=True)
class AssistantText:
    """One whole, non-blank text block the agent wrote.

    Attributes:
        text: The block's text.
        message_id: The model message it belongs to, when the agent reports one.
    """

    text: str
    message_id: str | None = None


@dataclass(frozen=True)
class ToolUse:
    """The agent called a tool (the call, not its result).

    Attributes:
        tool_use_id: The call's id; a subagent's events name it as their parent.
        name: The tool, e.g. "Bash" or "Agent".
        input: Its input as the agent sent it.
    """

    tool_use_id: str
    name: str
    input: Mapping[str, Any]


@dataclass(frozen=True)
class SubagentEvent:
    """Something a subagent did, tagged with the tool call that started it.

    Attributes:
        parent_tool_use_id: The parent's ToolUse that started the subagent.
        inner: What the subagent did.
    """

    parent_tool_use_id: str
    inner: "AssistantText | ToolUse"


@dataclass(frozen=True)
class SubagentStatus:
    """Where a subagent's task stands, from the agent's task_* notices.

    Attributes:
        tool_use_id: The parent's ToolUse that started the subagent.
        status: "running" while it works, else how it ended ("completed", "failed", ...).
        summary: A progress line while running, or what it concluded when it ended.
    """

    tool_use_id: str
    status: str
    summary: str


@dataclass(frozen=True)
class ContextUsage:
    """How full the main agent's context window is, as of the end of a turn.

    Attributes:
        tokens: Tokens in context (input, cached and output).
        window: The model's context window size in tokens.
    """

    tokens: int
    window: int


@dataclass(frozen=True)
class PlanUsage:
    """Account-wide plan usage, from the agent's rate-limit event (not about one session).

    Attributes:
        windows: Window name ("five_hour", "seven_day") to (utilization as a
            fraction, reset time in epoch seconds). A window the event lacks is absent.
        provider: Whose plan it is: "claude" or "codex".
    """

    windows: Mapping[str, tuple[float, int]]
    provider: str = "claude"


@dataclass(frozen=True)
class Compacted:
    """The conversation was compacted.

    Attributes:
        trigger: "manual" (a compact request) or "auto" (the agent did it itself).
        pre_tokens: Tokens in context before, when reported.
        post_tokens: Tokens in context after, when reported.
    """

    trigger: str
    pre_tokens: int | None = None
    post_tokens: int | None = None


@dataclass(frozen=True)
class SessionIdentified:
    """The agent reported which session id this conversation is stored under.

    It can change mid-session (Claude starts a new id after a clear), so
    resume must always use the latest one.
    """

    session_id: str


@dataclass(frozen=True)
class TurnEnded:
    """A turn finished, successfully or not.

    Attributes:
        session_id: The session id the result was reported under.
        final_text: The agent's final reply for the turn ("" when there was none).
        is_error: The turn failed (API error, max turns, interrupted, ...).
        error_detail: Why it failed, when is_error.
        session_total_cost_usd: The Claude session's running cost total, carried
            across a resume, or None when it didn't report one.
    """

    session_id: str
    final_text: str
    is_error: bool
    error_detail: str | None
    session_total_cost_usd: float | None


AgentEvent = (
    TextDelta
    | AssistantText
    | ToolUse
    | SubagentEvent
    | SubagentStatus
    | ContextUsage
    | Compacted
    | PlanUsage
    | SessionIdentified
    | TurnEnded
)
