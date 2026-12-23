"""SessionClient: the slice of ClaudeSDKClient a managed session uses, so tests can fake it.

The real client is claude_agent_sdk.ClaudeSDKClient (RoomClient for a room
session). In SDK 0.2.201 its background tasks are detached (not tied to an anyio
task group), so connect, query and disconnect may be called from different
asyncio tasks. Messages must be read continuously, though: the SDK buffers only
100 messages, and a full buffer stalls the permission callbacks that share its
read loop.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from typing import Any, Protocol

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, Message, PermissionMode

from claude_sessions.agents.claude.rooms.room_transport import RoomTransport


class SessionClient(Protocol):
    """One Claude Code CLI process speaking the SDK's streaming protocol."""

    async def connect(self) -> None:
        """Start the CLI and open the session."""
        ...

    async def query(self, prompt: str) -> None:
        """Send one user message."""
        ...

    def receive_messages(self) -> AsyncIterator[Message]:
        """Yield every message across all turns until the CLI's output ends."""
        ...

    async def interrupt(self) -> None:
        """Stop the running turn."""
        ...

    async def set_permission_mode(self, mode: PermissionMode) -> None:
        """Change the live session's permission mode."""
        ...

    async def set_model(self, model: str | None = None) -> None:
        """Switch the live session's model; raises when the CLI doesn't know it."""
        ...

    async def get_server_info(self) -> dict[str, Any] | None:
        """The CLI's initialize response (its commands among it), or None before connect()."""
        ...

    async def disconnect(self) -> None:
        """Stop the CLI. Safe to call more than once."""
        ...


ClientFactory = Callable[[ClaudeAgentOptions], SessionClient]

# The CLI's own commands, which ClaudeSession (adapter.py) sends as prompts.
COMPACT_COMMAND = "/compact"
CLEAR_COMMAND = "/clear"


logger = logging.getLogger(__name__)

FLAG_SETTINGS_DROPPED = (
    "Claude Code ignored this session's safety settings, so it was stopped. A value in the "
    "owner's Claude settings file is probably invalid."
)


class RoomClient(ClaudeSDKClient):
    """A client that won't talk to a CLI that dropped its flag settings, and leaves nothing alive.

    One value the CLI can't read (it checks the owner's settings more closely than we do) can
    make it ignore all of them without an error, Signal's secret rules included.
    """

    def __init__(self, options: ClaudeAgentOptions) -> None:
        """Run the CLI through a RoomTransport, which holds everything it starts."""
        self.processes = RoomTransport(options)
        super().__init__(options, transport=self.processes)
        self._closing = asyncio.Lock()

    async def disconnect(self) -> None:
        """Kill the CLI and all it started, disconnect, then check nothing is left.

        Raises:
            RuntimeError: Something is still alive.
        """
        async with self._closing:
            await self.processes.kill()
            try:
                await super().disconnect()
            except Exception:
                logger.exception("Disconnecting a killed room session failed")
            await self.processes.confirm_dead()

    async def connect(self, prompt: Any = None) -> None:
        """Start the CLI, then check what it loaded.

        Raises:
            RuntimeError: The flag settings aren't in effect; the CLI is stopped.
        """
        await super().connect(prompt)
        try:
            # shortcut: SDK 0.2.201 has no public call for this control request.
            assert self._query is not None
            loaded = await self._query._send_control_request({"subtype": "get_settings"})
            sent = json.loads(self.options.settings or "{}")
            is_loaded = has_flag_settings(loaded, sent)
        except BaseException:
            await self.disconnect()
            raise
        if not is_loaded:
            await self.disconnect()
            raise RuntimeError(FLAG_SETTINGS_DROPPED)
        if missing := missing_settings(loaded, sent):
            logger.warning("Claude Code left out these room settings: %s", ", ".join(missing))

    async def query(self, prompt: Any, session_id: str = "default") -> None:
        """Send one message as written (verbatim_prompts), except Signal's own two commands.

        The CLI only runs /compact and /clear from a message that isn't marked verbatim. Room
        text always comes in a frame, so it's never exactly one of them.
        """
        # shortcut: the SDK's option has no public per-message opt-out.
        self._verbatim_prompts = prompt not in (COMPACT_COMMAND, CLEAR_COMMAND)
        await super().query(prompt, session_id)


def _flag_source(loaded: dict[str, Any]) -> dict[str, Any]:
    """The flag settings in the CLI's get_settings reply; empty when it dropped them."""
    for source in loaded.get("sources") or []:
        if isinstance(source, dict) and source.get("source") == "flagSettings":
            return source.get("settings") or {}
    return {}


def missing_settings(loaded: dict[str, Any], sent: dict[str, Any]) -> list[str]:
    """The keys and permission rules we sent that the CLI didn't load (it skips a bad one)."""
    flags = _flag_source(loaded)
    given, kept = sent["permissions"], flags.get("permissions") or {}
    missing = [name for name in sent if name not in flags]
    missing += [f"permissions.{name}" for name in given if name not in kept]
    for kind in ("deny", "ask"):
        missing += [rule for rule in given.get(kind, []) if rule not in (kept.get(kind) or [])]
    return missing


def has_flag_settings(loaded: dict[str, Any], sent: dict[str, Any]) -> bool:
    """Whether the CLI's get_settings reply holds the deny rules and sandbox we sent."""
    flags = _flag_source(loaded)
    denied = (flags.get("permissions") or {}).get("deny") or []
    # The CLI skips a single malformed rule, as it does in the owner's own sessions.
    is_denying = sent["permissions"]["deny"][0] in denied
    return is_denying and ("sandbox" in flags) == ("sandbox" in sent)


def create_sdk_client(options: ClaudeAgentOptions) -> SessionClient:
    """The default ClientFactory: a real ClaudeSDKClient (not yet connected).

    Args:
        options: The session's options (see build_options).

    Returns:
        The client.
    """
    # Only a room session loads no settings files.
    return RoomClient(options) if options.setting_sources == [] else ClaudeSDKClient(options)
