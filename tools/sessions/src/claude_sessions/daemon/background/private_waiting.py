"""Starts private jobs that wait for their local model: once a minute, and at once when
the owner changes the endpoint or a source."""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.daemon.private.waiting import is_waiting, try_start
from claude_sessions.models import load_choices

if TYPE_CHECKING:
    from claude_sessions.daemon.events import EventBus
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

CHECK_SECONDS = 60
TICK_SECONDS = 5


def start(bus: "EventBus", manager: "SessionManager") -> asyncio.Task[None]:
    """Run the loop. It needs no events, so `bus` isn't used."""
    return asyncio.create_task(_run(manager))


async def _run(manager: "SessionManager") -> None:
    since_check, seen = CHECK_SECONDS, None
    while True:
        waiting = [session for session in manager.all_sessions() if is_waiting(session)]
        if waiting:
            choices = load_choices()
            settings = (choices.local.base_url, dict(choices.sources))
            if since_check >= CHECK_SECONDS or settings != seen:
                since_check, seen = 0, settings
                await check(manager)
        since_check += TICK_SECONDS
        await asyncio.sleep(TICK_SECONDS)


async def check(manager: "SessionManager") -> None:
    """Try every waiting job once. One that fails doesn't stop the others."""
    for session in manager.all_sessions():
        if not is_waiting(session):
            continue
        try:
            await try_start(manager, session)
        except Exception as error:  # The id and kind only: no job's words go in the log.
            kind = type(error).__name__
            logger.warning("Couldn't start private job %s (%s)", session.record.id, kind)
