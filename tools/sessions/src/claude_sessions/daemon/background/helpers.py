"""Background service: moves a local job that couldn't run (daemon.fallback), and tells a
manager how each of its helpers ended (daemon.helpers).

One reader for every event, so they are handled one at a time; the move is looked at first,
so a job that is moved or tried again isn't reported.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.daemon.events import EventBus, Subscription
from claude_sessions.daemon.fallback import Watch
from claude_sessions.daemon.helpers import end_interrupted, on_state

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

CLIENT_NAME = "helpers"


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None]:
    """Report helpers until cancelled.

    Args:
        bus: The event bus.
        manager: The daemon's agents.

    Returns:
        The task reading the bus.
    """
    end_interrupted(manager)
    # Subscribed before the task first runs, so no event falls in between.
    return asyncio.create_task(_run(bus, bus.subscribe(CLIENT_NAME), manager))


async def _run(bus: EventBus, subscription: Subscription, manager: "SessionManager") -> None:
    watch = Watch()
    while True:
        try:
            async for event in subscription:
                if event.get("type") in ("state", "ctx"):
                    await _handle(manager, watch, event)
        finally:
            subscription.close()
        if not subscription.is_dropped:
            return
        logger.warning("The %s service fell behind; resubscribing", CLIENT_NAME)
        subscription = bus.subscribe(CLIENT_NAME)


async def _handle(manager: "SessionManager", watch: Watch, event: dict) -> None:
    """One event; a failure is logged, so it can't end the service."""
    try:
        note = await watch.check(manager, event)
        if note is not None and event["type"] == "state":
            await on_state(manager, event, note)
    except Exception:
        logger.exception("Couldn't handle an event of agent %s", event.get("agent"))
