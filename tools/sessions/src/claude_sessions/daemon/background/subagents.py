"""Background service: feeds the bus's subagent events into the tree's registry (d10).

A Task-tool subagent is read-only and doesn't stream per token (the SDK can't),
so what arrives is each finished step as a "subagent" event, its progress and
end as "subagent_status" events, and the parent's tool call that started it.
The registry (daemon.tree.subagents) turns those into the subagent nodes
build_tree shows under their agent.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.tree import REGISTRY, SubagentRegistry

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

CLIENT_NAME = "subagents"


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None]:
    """Subscribe to the bus and record subagent activity until cancelled.

    Args:
        bus: The event bus.
        manager: Unused; every service gets it.

    Returns:
        The task reading the bus.
    """
    return asyncio.create_task(run(bus, REGISTRY))


async def run(bus: EventBus, registry: SubagentRegistry) -> None:
    """Apply every event to the registry. When the bus drops a slow subscription, resubscribe.

    A drop loses events, so the registry reloads what it missed from the saved
    transcripts. Runs until cancelled.
    """
    while True:
        subscription = bus.subscribe(CLIENT_NAME)
        try:
            async for event in subscription:
                registry.apply(event)
        finally:
            subscription.close()
        if not subscription.is_dropped:
            return
        logger.warning("The subagents service fell behind; resubscribing")
        registry.reload()
