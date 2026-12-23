"""Public API of claude_sessions.agents: the agent-neutral adapter interface (spec 7.17).

The daemon drives agents only through these types. Each agent's adapter lives
in its own subpackage (agents/claude/ for Claude Code), and only that
subpackage touches the agent's SDK.
"""

from claude_sessions.agents.adapter import (
    AgentAdapter,
    AgentSession,
    CallLogger,
    LaunchSpec,
    PrivateSpec,
    Question,
    QuestionAsker,
    QuestionOption,
    ToolCall,
    ToolCallDecider,
)
from claude_sessions.agents.capabilities import (
    REQUIRED_CAPABILITIES,
    AdapterRefusedError,
    Capability,
    require_capabilities,
)
from claude_sessions.agents.commands import (
    SESSION_COMMANDS,
    CommandInfo,
    CommandKind,
    session_commands,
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
from claude_sessions.agents.router import NOT_INSTALLED_WORDS, RoutingAdapter

__all__ = [
    "NOT_INSTALLED_WORDS",
    "REQUIRED_CAPABILITIES",
    "SESSION_COMMANDS",
    "AdapterRefusedError",
    "AgentAdapter",
    "AgentEvent",
    "AgentSession",
    "AssistantText",
    "CallLogger",
    "Capability",
    "CommandInfo",
    "CommandKind",
    "Compacted",
    "ContextUsage",
    "LaunchSpec",
    "PrivateSpec",
    "PlanUsage",
    "Question",
    "QuestionAsker",
    "QuestionOption",
    "RoutingAdapter",
    "SessionIdentified",
    "SubagentEvent",
    "SubagentStatus",
    "TextDelta",
    "ToolCall",
    "ToolCallDecider",
    "ToolUse",
    "TurnEnded",
    "require_capabilities",
    "session_commands",
]
