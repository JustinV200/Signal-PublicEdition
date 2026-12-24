"""AgentAdapter: the interface the daemon drives every coding agent through (spec 7.17).

An adapter knows one agent (Claude Code is the first, in agents/claude/). For
each managed session the daemon calls open() and then drives the returned
AgentSession: start it, send prompts, read its events, interrupt, compact or
clear it, change its permission mode or model, and list its commands. Whether a session is new or
resumed is decided by the LaunchSpec. Tool calls that need approval reach the
daemon as ToolCalls, and questions from the agent's ask tool as Questions.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from claude_sessions.agents.capabilities import Capability
from claude_sessions.agents.commands import CommandInfo
from claude_sessions.agents.events import AgentEvent
from claude_sessions.roles.room_limits import RoomPolicy


@dataclass(frozen=True)
class PrivateSpec:
    """What an adapter must hold a private agent to (roles.private_limits has its tools).

    Attributes:
        allow: The outside tools the owner ticked: "shell", "web", "mail".
        folder: Where everything the agent's CLI writes must go.
    """

    allow: tuple[str, ...]
    folder: Path


@dataclass(frozen=True)
class LaunchSpec:
    """What to launch: where, with which model and mode, and as which session.

    Exactly one of session_id (a new session with that id) and resume (an
    existing session id) is set.

    Attributes:
        cwd: The repo folder the agent runs in.
        model: Model name or alias ("sonnet"), or None for the agent's default.
        permission_mode: "default", "acceptEdits" or "plan".
        session_id: For a new session, the UUID to store it under.
        resume: For a resumed session, the existing session id.
        role: "main", "manager" or "adopted" (claude_sessions.roles), or None for a
            plain session. It picks the role's prompt and tool limits.
        agent_id: The daemon's id for the agent, written into its role prompt.
        name: What the owner calls the agent, else its repo's name. "" where that may be a
            room member's words.
        room: A room agent's policy (mode, picks, folder; roles.room_limits), else None.
        job: A helper agent's job ("building", "reviewing", ...), else None.
        is_abliterated: The model had its refusals removed, so the tool gate cuts its
            limits (models/abliterated/limits.py). Set by the router and nowhere else.
        private: Set for a private agent, else None.
        instructions: What the owner adds to a named manager's role prompt ("" for nothing
            more), else None.
        listed_commands: The owner's read-only commands this agent is told of. Only words for
            its prompt: whether a call may run is read from the list itself.
    """

    cwd: Path
    model: str | None
    permission_mode: str
    session_id: str | None = None
    resume: str | None = None
    role: str | None = None
    agent_id: str | None = None
    name: str = ""
    room: RoomPolicy | None = None
    job: str | None = None
    is_abliterated: bool = False
    private: PrivateSpec | None = None
    instructions: str | None = None
    listed_commands: tuple[str, ...] = ()


@dataclass(frozen=True)
class ToolCall:
    """One tool call the agent wants approved.

    Attributes:
        tool_name: The tool, e.g. "Bash".
        tool_input: Its input as the agent sent it.
        title: The agent's own prompt sentence ("Claude wants to read foo.txt"), if sent.
    """

    tool_name: str
    tool_input: Mapping[str, Any]
    title: str | None


ToolCallDecider = Callable[[ToolCall], Awaitable[bool]]
"""Returns True to allow the call. A decider that raises denies it."""

CallLogger = Callable[[ToolCall], None]
"""Records one call a room's full auto allows, before it runs; raises when it can't be
recorded, and the call is then refused."""


@dataclass(frozen=True)
class QuestionOption:
    """One listed answer to a Question.

    Attributes:
        label: The answer as the agent will read it back.
        description: What picking it means, as the agent wrote it.
    """

    label: str
    description: str


@dataclass(frozen=True)
class Question:
    """One question an agent asks the owner mid-task (spec 7.5a), from its ask tool.

    Attributes:
        text: The question; answers are keyed by it.
        header: A short label for it (may be empty).
        options: The listed answers.
        is_multi_select: Whether several options may be picked; their labels are
            then joined with ", " in the answer.
        recommended: The label of the option the agent recommends, or None.
    """

    text: str
    header: str
    options: tuple[QuestionOption, ...]
    is_multi_select: bool
    recommended: str | None


QuestionAsker = Callable[[tuple[Question, ...]], Awaitable[dict[str, str] | None]]
"""Asks the owner; returns each answered question's answer keyed by its text, or None
when the owner skipped them all (or didn't answer in time). An asker that raises counts
as skipped."""


class AgentSession(Protocol):
    """One live agent process holding one conversation."""

    async def start(self) -> None:
        """Start the agent and open (or resume) the session."""
        ...

    async def send(self, prompt: str) -> None:
        """Send one user message; the reply arrives through events()."""
        ...

    def events(self) -> AsyncIterator[AgentEvent]:
        """Yield every event across all turns until the agent process ends.

        Read it continuously: an agent may stall while its output isn't read.
        """
        ...

    async def interrupt(self) -> None:
        """Stop the running turn; it ends with a failed TurnEnded."""
        ...

    async def compact(self) -> None:
        """Compact the conversation; a Compacted event follows."""
        ...

    async def clear(self) -> None:
        """Start a fresh conversation in the same process (a new SessionIdentified may follow)."""
        ...

    async def set_permission_mode(self, mode: str) -> None:
        """Change the live session's permission mode.

        Raises:
            PermissionModeError: The mode isn't allowed (bypassPermissions never is).
        """
        ...

    async def set_model(self, model: str) -> None:
        """Switch the live session's model; the next turn runs on it.

        Raises:
            Exception: The agent refused the model (unknown name); the session
                keeps its current model and stays usable.
        """
        ...

    async def commands(self) -> list[CommandInfo]:
        """Every command this session offers: all session commands, then the agent's own.

        Session commands it can't do are listed unsupported with a reason.
        """
        ...

    async def close(self) -> None:
        """Stop the agent process. Safe to call more than once."""
        ...


class AgentAdapter(Protocol):
    """One kind of coding agent.

    Attributes:
        name: Short id shown in refusals and settings ("claude").
        capabilities: What the adapter supports; see capabilities.require_capabilities.
        spends_usage: Optional; only False skips the usage guard, a missing one is guarded.
    """

    name: str
    capabilities: frozenset[Capability]

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> AgentSession:
        """Prepare a session; nothing runs until its start().

        Args:
            spec: Where and how to launch, new or resumed.
            decide: Asks the owner about tool calls the agent would prompt for.
            ask: Asks the owner the questions the agent's ask tool raises; the
                adapter turns the answers (or a skip) into that tool's result.
            log_call: Records the calls a room's full auto allows; without it they
                are refused. Never stored.

        Returns:
            The session.

        Raises:
            PermissionModeError: spec's permission mode isn't allowed.
            ValueError: spec sets both or neither of session_id and resume.
        """
        ...
