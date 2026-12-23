"""Background service: keeps main up (d07). Feeds every bus event to a MainKeeper.

The keeper restarts main when its CLI dies, gives up
after too many restarts, and starts a main the last daemon left running
(daemon.lifecycle). The service installs its keeper so ensure_main and
restart can reset its count.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.config import load_settings
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.lifecycle import MainKeeper, install_main_keeper

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

CLIENT_NAME = "main-keeper"


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None]:
    """Keep main up until cancelled.

    Args:
        bus: The event bus.
        manager: The daemon's agents.

    Returns:
        The task reading the bus.
    """
    # shortcut: serve() doesn't pass its Settings to services (as in context.py); pass them
    # in if serve() ever gets settings from anywhere but the environment.
    return asyncio.create_task(run(bus, MainKeeper(bus, manager, load_settings())))


async def run(bus: EventBus, keeper: MainKeeper) -> None:
    """Install keeper, start main if it is down, then feed it every event until cancelled.

    When the bus drops this reader it resubscribes. A crash whose event was lost
    then shows as main in `error`; the next ensure_main (any chat send) restarts it.
    """
    install_main_keeper(keeper)
    try:
        keeper.start_main_if_down()
        while True:
            subscription = bus.subscribe(CLIENT_NAME)
            try:
                async for event in subscription:
                    keeper.handle(event)
            finally:
                subscription.close()
            if not subscription.is_dropped:
                return
            logger.warning("The main keeper fell behind; resubscribing")
    finally:
        install_main_keeper(None)
