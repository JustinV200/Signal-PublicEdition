"""ClaudeAdapter: Claude Code (through claude-agent-sdk) as an AgentAdapter.

open() builds the session's options (options.py) and an unconnected client;
ClaudeSession then maps the agent-neutral calls onto the SDK client.
Compact and clear are the CLI's own /compact and /clear commands, which work
on a live client (sdk-capabilities items 4 and 5). set_model and the command
list use the live client too (sdk-questions-commands items 5 and 6), and
AskUserQuestion calls become questions for the daemon (permissions.py).
"""

from collections.abc import AsyncIterator, Mapping
from typing import Any

from claude_agent_sdk import SystemMessage

from claude_sessions.agents.adapter import (
    CallLogger,
    LaunchSpec,
    QuestionAsker,
    ToolCallDecider,
)
from claude_sessions.agents.capabilities import REQUIRED_CAPABILITIES
from claude_sessions.agents.claude import command_line
from claude_sessions.agents.claude.client import (
    CLEAR_COMMAND,
    COMPACT_COMMAND,
    ClientFactory,
    SessionClient,
    create_sdk_client,
)
from claude_sessions.agents.claude.options import build_options
from claude_sessions.agents.claude.permissions import make_can_use_tool
from claude_sessions.agents.claude.translate import AGENT_NAME, ClaudeTranslator, claude_commands
from claude_sessions.agents.commands import CommandInfo
from claude_sessions.agents.events import AgentEvent
from claude_sessions.approvals import validate_permission_mode
from claude_sessions.models import ModelRefused, cap_model_command


class ClaudeSession:
    """One Claude Code CLI process, driven through the AgentSession interface."""

    def __init__(self, client: SessionClient) -> None:
        """Wrap an unconnected client.

        Args:
            client: The SDK client (a fake in tests).
        """
        self.client = client
        self._translator = ClaudeTranslator()
        # The latest system/init data; it names the terminal-only commands.
        self._init: Mapping[str, Any] | None = None

    async def start(self) -> None:
        """Start the CLI; options decide whether the session is new or resumed."""
        await self.client.connect()

    async def send(self, prompt: str) -> None:
        """Send one user message (a /model command is capped at the ceiling first)."""
        await self.client.query(cap_model_command(prompt))

    async def events(self) -> AsyncIterator[AgentEvent]:
        """Translate every message until the CLI's output ends."""
        async for message in self.client.receive_messages():
            if isinstance(message, SystemMessage) and message.subtype == "init":
                self._init = message.data
            for event in self._translator.translate(message):
                yield event

    async def interrupt(self) -> None:
        """Stop the running turn (it ends with an error_during_execution result)."""
        await self.client.interrupt()

    async def compact(self) -> None:
        """Compact the conversation; a compact_boundary (Compacted) follows."""
        await self.client.query(COMPACT_COMMAND)

    async def clear(self) -> None:
        """Clear the conversation; the CLI then reports a new session id."""
        await self.client.query(CLEAR_COMMAND)

    async def set_permission_mode(self, mode: str) -> None:
        """Change the live mode.

        Raises:
            PermissionModeError: The mode isn't allowed (bypassPermissions never is).
        """
        await self.client.set_permission_mode(validate_permission_mode(mode))

    async def set_model(self, model: str) -> None:
        """Switch the model; the next turn runs on it.

        Raises:
            Exception: The CLI doesn't know the model; it keeps its current one.
        """
        await self.client.set_model(model)

    async def commands(self) -> list[CommandInfo]:
        """Signal's session commands, then the CLI's own (see claude_commands)."""
        return claude_commands(await self.client.get_server_info(), self._init)

    async def close(self) -> None:
        """Stop the CLI. Safe to call more than once."""
        await self.client.disconnect()


class ClaudeAdapter:
    """Claude Code: has every required capability."""

    name = AGENT_NAME
    capabilities = REQUIRED_CAPABILITIES

    def __init__(self, client_factory: ClientFactory = create_sdk_client) -> None:
        """Create the adapter.

        Args:
            client_factory: Builds SDK clients; tests pass a fake.
        """
        self._client_factory = client_factory

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> ClaudeSession:
        """Prepare a session; the CLI starts in its start().

        Args:
            spec: Where and how to launch, new or resumed.
            decide: Asks the owner about tool calls the CLI would prompt for.
            ask: Asks the owner the questions of the agent's AskUserQuestion calls.
            log_call: Records the calls a room's full auto allows.

        Returns:
            The session.

        Raises:
            PermissionModeError: spec's permission mode isn't allowed.
            ValueError: spec sets both or neither of session_id and resume.
            ModelRefused: Its prompt is too long for Windows' command line. Not about the
                model, but what every launch already turns into words.
        """
        options = build_options(spec, make_can_use_tool(decide, ask), log_call)
        words = command_line.length_refusal(options, bool(spec.instructions))
        if words is not None:
            raise ModelRefused(words)
        return ClaudeSession(self._client_factory(options))

    def length_refusal(self, spec: LaunchSpec) -> str | None:
        """Why open() would refuse spec as too long, or None. Asked before a live agent is
        stopped to be started again."""
        if not command_line.IS_WINDOWS:
            return None
        return command_line.length_refusal(build_options(spec, None), bool(spec.instructions))
