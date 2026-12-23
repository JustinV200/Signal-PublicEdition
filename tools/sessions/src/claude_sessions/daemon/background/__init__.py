"""Background services: every module in this package is a bus subscriber the daemon starts.

Each module defines `start(bus, manager)`, which subscribes to the bus and may
return the asyncio.Task it runs in. serve() calls start_services once the
agents are loaded and stop_services on the way out. Adding a service means
adding its module here; serve.py never changes. A module without `start` stops
the daemon at start, like a broken op module.
"""

import asyncio
import importlib
import logging
import pkgutil
import sys
from collections.abc import Callable
from types import ModuleType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from claude_sessions.daemon.events import EventBus
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

StartService = Callable[["EventBus", "SessionManager"], Any]


class BackgroundServiceError(RuntimeError):
    """A module in the background package has no start(bus, manager)."""


def discover_services(package: ModuleType) -> list[StartService]:
    """Import every module in package and collect their start functions, in name order.

    Args:
        package: The package to scan (this one, or a test's).

    Returns:
        Each module's start.

    Raises:
        BackgroundServiceError: A module has no callable start.
    """
    starts: list[StartService] = []
    for info in sorted(pkgutil.iter_modules(package.__path__, f"{package.__name__}.")):
        start = getattr(importlib.import_module(info.name), "start", None)
        if not callable(start):
            raise BackgroundServiceError(f"{info.name} has no start(bus, manager)")
        starts.append(start)
    return starts


def start_services(
    bus: "EventBus", manager: "SessionManager", package: ModuleType | None = None
) -> list[asyncio.Task[Any]]:
    """Start every background service.

    Args:
        bus: The event bus they subscribe to.
        manager: The daemon's sessions, for services that act on agents.
        package: Where to find them; this package by default.

    Returns:
        The tasks the services returned, for stop_services.

    Raises:
        BackgroundServiceError: See discover_services.
    """
    starts = discover_services(package or sys.modules[__name__])
    started = [start(bus, manager) for start in starts]
    logger.info("Started %d background services", len(starts))
    return [task for task in started if isinstance(task, asyncio.Task)]


async def stop_services(tasks: list[asyncio.Task[Any]]) -> None:
    """Cancel the services' tasks and wait for them to finish.

    Args:
        tasks: What start_services returned.
    """
    for task in tasks:
        task.cancel()
    for outcome in await asyncio.gather(*tasks, return_exceptions=True):
        if isinstance(outcome, Exception):
            logger.error("A background service failed", exc_info=outcome)
