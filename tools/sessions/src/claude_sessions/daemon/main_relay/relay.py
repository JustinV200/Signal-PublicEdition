"""The relay loop and note helpers the background relays share (approvals, questions).

A relay reads one event type off the bus and, for one raised by a manager,
queues a note to main. Everything in a note that came from the manager is
escaped so it can't open or close the note's fence tags, or make Claude Code attach a
file to the note (it expands `@path` in a prompt by itself). When main hasn't
read room text and the asker has, main gets a fixed note with ids only.
"""

import html
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from signal_untrusted import escape_triggers

from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.room_text import is_hidden_from
from claude_sessions.daemon.session import SessionError
from claude_sessions.roles import MAIN_ROLE
from claude_sessions.text import truncate

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

# The name, tool and id sit outside the fence, so they're kept to one short line.
MAX_LABEL_CHARS = 80

_WITHHELD_NOTE = (
    "Agent {agent} {ask}. What it says is withheld: this agent has read room text. The owner "
    "reads and answers this one on the console or the phone. Tell them it's waiting. Don't "
    "answer it for them, and don't open it unless they ask."
)
_ASKS = {"approval": "needs an approval ({id})", "question": "has a question ({id})"}
_NEEDS_OWNER_NOTE = (
    "[Signal] Manager {agent} says it needs the owner. Tell them to open it on the console."
)

# (asking manager's name, the bus event) -> the note main gets.
NoteFor = Callable[[str, dict[str, Any]], str]


async def run_relay(
    bus: EventBus,
    client_name: str,
    event_type: str,
    relay_event: Callable[["SessionManager", dict[str, Any]], Any],
    manager: "SessionManager",
) -> None:
    """Relay every event of one type; resubscribe when the bus drops this reader.

    Events missed in a drop aren't relayed; they still show on the console or
    as dialogs. Runs until cancelled.

    Args:
        bus: The event bus.
        client_name: The subscriber's name on the bus.
        event_type: The event type to relay ("approval", "question").
        relay_event: Awaited with (manager, event) for each one.
        manager: The daemon's agents.
    """
    while True:
        subscription = bus.subscribe(client_name)
        try:
            async for event in subscription:
                if event.get("type") == event_type:
                    await relay_event(manager, event)
        finally:
            subscription.close()
        if not subscription.is_dropped:
            return
        logger.warning("The %s fell behind; resubscribing", client_name)


async def relay_to_main(
    manager: "SessionManager", event: dict[str, Any], note_for: NoteFor
) -> None:
    """Queue a note to main about one event from a manager, unless it is main's own.

    Main not existing or not running skips it with a log: the request still
    waits on the console or as a dialog, and times out by itself.

    Args:
        manager: The daemon's agents.
        event: The bus event; its "agent" is the asker.
        note_for: Builds the note from the asker's name and the event.
    """
    agents = {agent["id"]: agent for agent in manager.list()}
    asker = agents.get(event.get("agent"))
    main = next((agent for agent in agents.values() if agent["role"] == MAIN_ROLE), None)
    # A private agent's questions and calls are the owner's alone.
    if asker is None or asker["role"] == MAIN_ROLE or asker.get("is_private"):
        return
    sessions = manager.by_id()
    if main is not None and is_hidden_from(sessions, main["id"], asker["id"]):
        ask = _ASKS[event["type"]].format(id=event["id"])
        note = _WITHHELD_NOTE.format(agent=asker["id"], ask=ask)
    else:
        note = note_for(asker["name"], event)
    await _send_to_main(manager, note, f"{event.get('type')} {event.get('id')}")


async def tell_main_needs_owner(manager: "SessionManager", agent_id: str) -> bool:
    """Tell main that a manager says it needs the owner, in the daemon's words and the id only.

    Returns:
        False when main isn't there, isn't running or refused it (logged).
    """
    note = _NEEDS_OWNER_NOTE.format(agent=agent_id)
    return await _send_to_main(manager, note, f"needs_owner of {agent_id}")


async def _send_to_main(manager: "SessionManager", note: str, about: str) -> bool:
    """Queue a note to main; False (logged) when main can't take it."""
    main = next((agent for agent in manager.list() if agent["role"] == MAIN_ROLE), None)
    # Between the two processes of a switch main isn't live, and the note waits for it.
    held = main and getattr(manager.by_id().get(main["id"]), "hold", None)
    if main is None or not (main["is_live"] or held):
        logger.info("Main isn't running; %s isn't relayed", about)
        return False
    try:
        await manager.send(main["id"], note)
    except SessionError:
        # Main stopped between the check and the send; the console or dialog still asks.
        logger.warning("Couldn't relay %s to main", about, exc_info=True)
        return False
    return True


def label(text: str) -> str:
    """A short one-line, escaped form of text for outside the fence."""
    return escaped(truncate(text, MAX_LABEL_CHARS))


def escaped(text: str) -> str:
    """Text with <, > and & escaped, so it can't open or close a tag in the note, and
    Claude Code's own prompt triggers (`@path`, ultrathink) too."""
    return escape_triggers(html.escape(text, quote=False))
