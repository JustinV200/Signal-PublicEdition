"""Background service: commits the main checkout's live life/ notes every 10 minutes.

The sync runs here, not in the scheduler: it must share the main checkout's
lock with `sessions land` (repos.life_sync). The first pass comes 60 s after
the daemon starts. A busy lock or a failed pass is logged and the next pass
tries again; nothing here can stop the daemon.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING

from claude_sessions.config import REPO_ROOT
from claude_sessions.daemon.events import EventBus
from claude_sessions.repos.life_sync import (
    FAILED,
    RECENT_CHANGE_REASON,
    SKIPPED,
    SYNCED,
    LifeSyncResult,
    LockBusy,
    main_checkout_lock,
    sync_life,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

FIRST_RUN_DELAY_S = 60.0
INTERVAL_S = 600.0
PROBLEMS = (FAILED, SKIPPED)

Sleep = Callable[[float], Awaitable[None]]


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None] | None:
    """Start the sync loop for this repo's life/, or nothing when there is no life/ folder.

    Args:
        bus: Unused; every service gets it.
        manager: Unused; every service gets it.
    """
    if not (REPO_ROOT / "life").is_dir():
        return None
    return asyncio.create_task(run(REPO_ROOT))


def _sync_once(repo: Path) -> LifeSyncResult | None:
    """One locked pass; returns its result, or None when the lock is busy."""
    try:
        with main_checkout_lock(repo, wait_s=0):
            result = sync_life(repo)
    except LockBusy:
        logger.debug("Life sync: the main checkout is locked; trying again later")
        return None
    if result.status == SYNCED:
        logger.info("Life sync committed %d file(s) as %s", len(result.paths), result.commit)
    else:
        logger.debug("Life sync %s: %s", result.status, result.reason)
    return result


async def run(repo: Path, sleep: Sleep = asyncio.sleep) -> None:
    """Sync every INTERVAL_S (first after FIRST_RUN_DELAY_S) until cancelled.

    Files skipped for a lasting reason are warned about only when that set
    changes, so a lock file left open for a day doesn't fill the log. Files
    skipped only because they changed in the last minute are logged at debug:
    the next pass takes them.
    """
    last_skipped: dict[str, str] = {}
    last_problem: tuple[str, str] | None = None
    await sleep(FIRST_RUN_DELAY_S)
    while True:
        try:
            result = await asyncio.to_thread(_sync_once, repo)
            if result is not None:
                lasting = {
                    path: reason
                    for path, reason in result.skipped.items()
                    if reason != RECENT_CHANGE_REASON
                }
                if lasting and lasting != last_skipped:
                    logger.warning("Life sync left %d file(s) alone: %s", len(lasting), lasting)
                last_skipped = lasting
                recent = len(result.skipped) - len(lasting)
                if recent > 0:
                    logger.debug(
                        "Life sync left %d recently changed file(s) for the next pass", recent
                    )
                # FAILED and SKIPPED are warned once per change, not every 10 minutes.
                problem = (result.status, result.reason) if result.status in PROBLEMS else None
                if problem is not None and problem != last_problem:
                    logger.warning("Life sync %s: %s", *problem)
                last_problem = problem
        except Exception:
            # One bad pass (git hiccup, a file in use) mustn't end the service.
            logger.exception("Life sync failed")
        await sleep(INTERVAL_S)
