"""Background service: context management (d04). Feeds every bus event to a ContextKeeper.

The keeper compacts an agent whose `ctx` event crossed its threshold, clears a
manager through a handoff after its compactions run out, and notes every
compaction in the chat (daemon.context). The service installs its keeper so
the compact and clear ops reach it.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.config import load_settings
from claude_sessions.daemon.context import ContextKeeper, install_keeper
from claude_sessions.daemon.events import EventBus

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

CLIENT_NAME = "context"


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None]:
    """Start context management for the daemon's agents until cancelled.

    Args:
        bus: The event bus.
        manager: The daemon's agents.

    Returns:
        The task reading the bus.
    """
    # shortcut: serve() doesn't pass its Settings to services, so they're read again from the
    # environment (the same source serve's come from); pass them in if serve() ever gets others.
    return asyncio.create_task(run(bus, ContextKeeper(bus, manager, load_settings())))


async def run(bus: EventBus, keeper: ContextKeeper) -> None:
    """Install keeper and feed it every event; resubscribe when the bus drops this reader.

    Events missed in a drop are lost; the next turn's `ctx` event brings the
    keeper up to date. Runs until cancelled, then uninstalls the keeper.
    """
    install_keeper(keeper)
    try:
        while True:
            subscription = bus.subscribe(CLIENT_NAME)
            try:
                async for event in subscription:
                    keeper.handle(event)
            finally:
                subscription.close()
            if not subscription.is_dropped:
                return
            logger.warning("The context service fell behind; resubscribing")
    finally:
        install_keeper(None)
