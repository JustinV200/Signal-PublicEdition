"""How a wait ends: which run ends it, and the note its agent gets when it ends undelivered.

A wait whose item ran (`ran`) was delivered by the scheduler's message_agent action. One that
ends any other way (its run was skipped, failed or missed, or its item was deleted) never
reached the agent, so the agent is told here, through the daemon's own `send` (which the
scheduler's guards don't apply to), and it's logged. Otherwise a manager waiting on a
"check back in an hour" would sit idle forever.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from signal_untrusted import escape_triggers, safe_json

from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.waits.store import Wait

logger = logging.getLogger(__name__)

TIME_KIND = "time"
DELIVERED = "ran"
SKIPPED = "skipped"
# A run with one of these ends any wait; a skipped run ends only a time wait, whose one
# slot is then used up (an event wait tries again on the next event).
ENDING_RESULTS = frozenset({DELIVERED, "failed", "missed"})
ITEM_GONE = "its scheduler item was deleted"
NO_REASON = "the scheduler gave no reason"

# Sends one prompt to an agent (SessionManager.send).
TellAgent = Callable[[str, str], Awaitable[Any]]


def is_time_wait(wait: Wait) -> bool:
    """Whether the wait is a time wait.

    An old wait saved without its kind falls back to whether the scheduler gave a next run.
    """
    return wait.kind == TIME_KIND if wait.kind else wait.next_check is not None


def ending_run(wait: Wait, runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The run record that ends the wait, or None while it's still open."""
    is_time = is_time_wait(wait)
    for run in runs:
        result = run.get("result")
        if run.get("item_id") == wait.item_id and (
            result in ENDING_RESULTS or (is_time and result == SKIPPED)
        ):
            return run
    return None


def ended_waits(
    waits: list[Wait], items: list[dict[str, Any]], runs: list[dict[str, Any]]
) -> list[tuple[Wait, dict[str, Any] | None]]:
    """Each wait that is over, with the run that ended it (None: its item is gone)."""
    present = {item.get("id") for item in items}
    ended: list[tuple[Wait, dict[str, Any] | None]] = []
    for wait in waits:
        run = ending_run(wait, runs)
        if run is not None or wait.item_id not in present:
            ended.append((wait, run))
    return ended


def ended_note(wait: Wait, reason: str) -> str:
    """The note for a wait that ended without reaching its agent, in Signal's words."""
    # The agent's own words, but they may quote a mail or page: escaped, so Claude Code
    # doesn't expand an `@path` in them (or in the scheduler's reason).
    what, why = safe_json(wait.what), escape_triggers(" ".join(reason.split()))
    return (
        f"[Signal] Your wait {wait.id} ended without firing: {why}. "
        f"You were waiting for: {what}. Check on it yourself now, or make a new wait."
    )


async def tell_ended(tell: TellAgent, wait: Wait, run: dict[str, Any] | None) -> None:
    """Log and tell the agent when its wait ended undelivered; an agent that can't take it is
    logged. `run`: the one that ended it (None: its item is gone)."""
    if run is not None and run.get("result") == DELIVERED:
        return
    reason = ITEM_GONE if run is None else str(run.get("reason") or NO_REASON)
    logger.warning("Wait %s of %s ended undelivered: %s", wait.id, wait.agent_id, reason)
    try:
        await tell(wait.agent_id, ended_note(wait, reason))
    except SessionError as error:
        logger.warning("Couldn't tell %s its wait %s ended: %s", wait.agent_id, wait.id, error)
