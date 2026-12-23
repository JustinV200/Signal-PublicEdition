"""PromptQueue: prompts sent to a busy agent, held until its running turn ends (spec 7.2).

Each ManagedSession owns one. A prompt gets its turn id when it is sent, so the
send op can return the id at once and the events of that prompt's turn, when it
starts later, carry the same id. Stop & send puts its prompt ahead of the rest.
Prompts that can never be sent (the agent stopped or broke) are logged and
published as a `dropped` event, since clients already showed them as queued.
A compact or clear (Control) waits in the same queue, so it runs between turns.
"""

import logging
from collections import deque
from dataclasses import dataclass
from enum import StrEnum

from claude_sessions.agents import AgentSession
from claude_sessions.daemon.events import AgentPublisher, new_turn_id

logger = logging.getLogger(__name__)


class DropReason(StrEnum):
    """Why queued prompts were dropped (the `reason` of a `dropped` event)."""

    STOPPED = "stopped"  # The session was stopped.
    CRASHED = "crashed"  # The agent process ended by itself.
    SEND_FAILED = "send_failed"  # Sending a prompt failed, so the session is in error.


class Control(StrEnum):
    """A command on the conversation itself, run as a turn of its own (spec 7.1, 7.2)."""

    COMPACT = "compact"
    CLEAR = "clear"


@dataclass(frozen=True)
class QueuedPrompt:
    """One prompt (or control command) waiting for its turn.

    Attributes:
        turn_id: The id its turn's events will carry.
        prompt: The user message ("" for a control command).
        control: The command to run instead of sending prompt, or None.
        is_quiet: Its turn ends without a "finished" note (control commands always do).
    """

    turn_id: str
    prompt: str
    control: Control | None = None
    is_quiet: bool = False

    @property
    def is_message(self) -> bool:
        """True for what someone told the agent, not a control command or the daemon's own."""
        return self.control is None and not self.is_quiet


@dataclass(frozen=True)
class Sent:
    """What a send did with its prompt.

    Attributes:
        turn_id: The id the prompt's turn carries (now, or when it leaves the queue).
        queued: True when it waits for the running turn to end.
    """

    turn_id: str
    queued: bool


class PromptQueue:
    """The prompts waiting on one agent, in delivery order."""

    def __init__(self, agent_id: str, events: AgentPublisher) -> None:
        """Start empty.

        Args:
            agent_id: The agent's id, for log lines.
            events: Where `dropped` events are published.
        """
        self._agent_id = agent_id
        self._events = events
        self._waiting: deque[QueuedPrompt] = deque()

    def __len__(self) -> int:
        """How many prompts wait."""
        return len(self._waiting)

    @property
    def next_turn_id(self) -> str | None:
        """The turn id of the next to be delivered, or None when none waits."""
        return self._waiting[0].turn_id if self._waiting else None

    @property
    def last_turn_id(self) -> str | None:
        """The turn id of the last to be delivered, or None when none waits."""
        return self._waiting[-1].turn_id if self._waiting else None

    def messages(self) -> list[str]:
        """The waiting prompts' texts in delivery order, without the daemon's own items."""
        return [waiting.prompt for waiting in self._waiting if waiting.is_message]

    def add(
        self,
        prompt: str,
        is_first: bool = False,
        control: Control | None = None,
        is_quiet: bool = False,
    ) -> Sent:
        """Queue a prompt under a new turn id.

        Args:
            prompt: The user message.
            is_first: Put it ahead of every waiting prompt (Stop & send, a control command).
            control: Queue this command instead of a prompt.
            is_quiet: End its turn without a "finished" note.

        Returns:
            Its turn id, marked queued.
        """
        waiting = QueuedPrompt(new_turn_id(), prompt, control, is_quiet)
        if is_first:
            self._waiting.appendleft(waiting)
        else:
            self._waiting.append(waiting)
        return Sent(waiting.turn_id, queued=True)

    def put_back(self, waiting: QueuedPrompt) -> None:
        """Return a popped prompt to the front (it couldn't be sent, and is then dropped)."""
        self._waiting.appendleft(waiting)

    def pop(self) -> QueuedPrompt | None:
        """Take the next prompt to deliver, or None when none waits."""
        return self._waiting.popleft() if self._waiting else None

    def remove(self, turn_id: str) -> bool:
        """Take back a prompt that is still waiting (a Stop & send whose interrupt failed).

        Returns:
            True if it was waiting; False if it was already delivered or dropped.
        """
        for waiting in self._waiting:
            if waiting.turn_id == turn_id:
                self._waiting.remove(waiting)
                return True
        return False

    def drop_all(self, reason: DropReason) -> list[str]:
        """Forget every waiting prompt, logging and publishing their turn ids.

        Args:
            reason: Why they can never be sent.

        Returns:
            The dropped prompts' turn ids, oldest first (none: nothing is published).
        """
        turn_ids = [waiting.turn_id for waiting in self._waiting]
        self._waiting.clear()
        if turn_ids:
            logger.warning(
                "Dropped %d queued prompts for %s: %s", len(turn_ids), self._agent_id, reason
            )
            # shortcut: nothing shows this yet; the console's c02 bridge should mark these
            # turn ids' deliveries failed when it lands (M1 wave 6).
            self._events.dropped(turn_ids, reason.value)
        return turn_ids


async def send_item(agent: AgentSession, waiting: QueuedPrompt) -> None:
    """Send one queued item to the agent: its control command, or else its prompt.

    Args:
        agent: The live agent.
        waiting: What to send.

    Raises:
        Exception: Whatever the agent's send, compact or clear raised.
    """
    if waiting.control is Control.COMPACT:
        await agent.compact()
    elif waiting.control is Control.CLEAR:
        await agent.clear()
    else:
        await agent.send(waiting.prompt)
