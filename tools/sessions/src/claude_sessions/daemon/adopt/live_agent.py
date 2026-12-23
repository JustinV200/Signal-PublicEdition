"""LiveAdoptedAgent: a session still open in VS Code or a terminal, driven as an AgentSession.

The SessionManager wraps an adopted live session in a normal ManagedSession
whose adapter is a LiveAdapter, so queueing, the tree, the event bus and
voice notes work as for any manager. Underneath, nothing is launched: send()
writes to the session's inbox as a peer (inbox.py) and events() polls the
registry entry and the transcript (tail.py, turns.py) until the process goes
away. The owning process stays the only writer to the transcript.

What a peer can't do (spec 7.3, adopt-live-session.md "Limits"): interrupt,
compact, clear, mode and model changes and the command list raise an AdoptError, and the session's
permission prompts stay in VS Code or the terminal. Taking the session over
(resuming it through the SDK once it is closed there) restores them.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.agents import (
    REQUIRED_CAPABILITIES,
    AgentEvent,
    CallLogger,
    CommandInfo,
    LaunchSpec,
    QuestionAsker,
    SessionIdentified,
    ToolCallDecider,
)
from claude_sessions.daemon.adopt.errors import AdoptError
from claude_sessions.daemon.adopt.inbox import send_peer
from claude_sessions.daemon.adopt.liveness import is_same_process
from claude_sessions.daemon.adopt.registry import (
    LiveSession,
    default_sessions_dir,
    entry_path,
    read_entry,
    read_peer_token,
)
from claude_sessions.daemon.adopt.tail import TranscriptTail, entry_events, find_transcript
from claude_sessions.daemon.adopt.turns import TurnTracker
from claude_sessions.repos import default_projects_dir

logger = logging.getLogger(__name__)

# The research spike's poll rate: status flips show within a second of a send.
POLL_S = 0.25
NOT_WHILE_OPEN = (
    "isn't available while the session is open in VS Code or a terminal; "
    "close it there, then resume it to take it over"
)
CLOSED_ELSEWHERE = (
    "the session was closed in VS Code or the terminal; resume it to take it over here"
)


@dataclass(frozen=True)
class ClaudeDirs:
    """Where Claude Code keeps its live-session registry and its transcripts."""

    sessions_dir: Path
    projects_dir: Path

    @classmethod
    def default(cls) -> "ClaudeDirs":
        """The folders under $CLAUDE_CONFIG_DIR, or ~/.claude."""
        return cls(default_sessions_dir(), default_projects_dir())


class LiveAdoptedAgent:
    """One adopted live session; see the module docstring."""

    def __init__(
        self, live: LiveSession, dirs: ClaudeDirs, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Wrap a live registry entry. Nothing is read until start().

        Args:
            live: The session, as found in the registry when it was adopted.
            dirs: Where its registry entry and transcript are.
            clock: Monotonic seconds (the turn tracker's start timeout).
        """
        self._live = live
        self._dirs = dirs
        self._session_id = live.session_id
        self._peer_token = ""  # A secret: never logged or shown.
        self._tail: TranscriptTail | None = None
        self._turns = TurnTracker(clock)
        self._is_closed = False

    async def start(self) -> None:
        """Read the inbox key and start watching the transcript from its current end.

        Raises:
            AdoptError: The session has no usable inbox key (it closed, or the format changed).
        """
        live = self._live
        self._peer_token = await asyncio.to_thread(
            read_peer_token, self._dirs.sessions_dir, live.pid, live.proc_start
        )
        self._tail = await asyncio.to_thread(self._open_tail, True)

    async def send(self, prompt: str) -> None:
        """Deliver prompt to the session's inbox; the session queues it if busy.

        Raises:
            AdoptInboxError: See inbox.send_peer.
        """
        await send_peer(self._live.socket_path, self._peer_token, prompt)
        self._turns.sent()

    async def events(self) -> AsyncIterator[AgentEvent]:
        """Yield replies and turn ends until close() is called.

        Raises:
            AdoptError: The session's process is gone (closed where it was open);
                the agent's error then says so instead of "the CLI exited".
        """
        while not self._is_closed:
            reading = await asyncio.to_thread(self._read)
            if reading is None:
                logger.info("Adopted live session pid %d closed", self._live.pid)
                raise AdoptError(CLOSED_ELSEWHERE)
            status, events = reading
            ended = self._turns.observe(status, events, self._session_id)
            for event in [*events, *([ended] if ended else [])]:
                yield event
            await asyncio.sleep(POLL_S)

    async def interrupt(self) -> None:
        """Refused: a peer can't stop the live session's turn."""
        raise AdoptError(f"Interrupt {NOT_WHILE_OPEN}")

    async def compact(self) -> None:
        """Refused: a peer's /compact arrives as plain text."""
        raise AdoptError(f"Compact {NOT_WHILE_OPEN}")

    async def clear(self) -> None:
        """Refused: a peer's /clear arrives as plain text."""
        raise AdoptError(f"Clear {NOT_WHILE_OPEN}")

    async def set_permission_mode(self, mode: str) -> None:
        """Refused: the live session's mode is its owner's to set."""
        raise AdoptError(f"Changing the permission mode {NOT_WHILE_OPEN}")

    async def set_model(self, model: str) -> None:
        """Refused: the live session's model is its owner's to set."""
        raise AdoptError(f"Changing the model {NOT_WHILE_OPEN}")

    async def commands(self) -> list[CommandInfo]:
        """Refused: a peer can't read the live session's command list."""
        raise AdoptError(f"Listing commands {NOT_WHILE_OPEN}")

    async def close(self) -> None:
        """Stop watching; the live session itself keeps running."""
        self._is_closed = True

    def _read(self) -> tuple[str, list[AgentEvent]] | None:
        """One poll (in a worker thread): status and new events, or None once the process is gone.

        Runs only from events(), one poll at a time, so it may update the tail and session id.
        """
        live = self._live
        try:
            entry = read_entry(entry_path(self._dirs.sessions_dir, live.pid))
        except ValueError as error:
            # Half-written mid-update; the next poll reads it whole.
            logger.debug("Registry entry unreadable this poll: %s", error)
            return live.status, []
        if entry is None or entry.proc_start != live.proc_start:
            return None
        if not is_same_process(live.pid, live.proc_start):
            return None
        events: list[AgentEvent] = []
        if entry.session_id != self._session_id:
            # A /clear in the live session starts a new transcript under the same process.
            self._session_id, self._tail = entry.session_id, None
            events.append(SessionIdentified(entry.session_id))
        if self._tail is None:
            # Created after adoption (or after a /clear), so all of it is new.
            self._tail = self._open_tail(False)
        if self._tail is not None:
            events.extend(self._new_events(self._tail))
        return entry.status, events

    def _new_events(self, tail: TranscriptTail) -> list[AgentEvent]:
        """The events in what the transcript gained; none this poll if it can't be read."""
        try:
            entries = tail.read_new()
        except OSError as error:
            logger.debug("Transcript unreadable this poll: %s", error)
            return []
        return [event for entry in entries for event in entry_events(entry)]

    def _open_tail(self, is_from_end: bool) -> TranscriptTail | None:
        """A tail on the current transcript, or None while there is none or it can't be read."""
        try:
            path = find_transcript(self._dirs.projects_dir, self._session_id)
            return TranscriptTail(path, is_from_end) if path is not None else None
        except OSError as error:
            logger.debug("Transcript not readable yet: %s", error)
            return None


class LiveAdapter:
    """Opens the one LiveAdoptedAgent for an adopted live session (see the module docstring).

    Attributes:
        name: Shown in refusals.
        capabilities: The full minimum, which SessionDeps requires of every adapter;
            what a live session can't do raises per call instead.
    """

    name = "claude-live"
    capabilities = REQUIRED_CAPABILITIES

    def __init__(self, live: LiveSession, dirs: ClaudeDirs) -> None:
        """Remember which live session open() attaches to."""
        self._live = live
        self._dirs = dirs

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> LiveAdoptedAgent:
        """Attach to the live session; the rest goes unused (its own UI asks and approves)."""
        return LiveAdoptedAgent(self._live, self._dirs)
