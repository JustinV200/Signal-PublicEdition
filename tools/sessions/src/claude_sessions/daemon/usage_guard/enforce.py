"""Refuses a new manager when the usage tool says pause, and warns main (spec 7.1).

Called before an agent is created (create_manager op, room requests). `force` skips it, and so
does an adapter that spends no usage (`spends_usage`). The owner's usage cap (Settings >
Models) replaces both limits; "none" lets everything through.
"""

import logging
from typing import TYPE_CHECKING

from claude_sessions.config import Settings
from claude_sessions.daemon.session import SessionError, adapter_of
from claude_sessions.daemon.usage_guard.check import UsageVerdict, check_usage, usage_limits
from claude_sessions.models import ModelRefused, load_choices
from claude_sessions.models.choices import NO_CAP
from claude_sessions.roles import MAIN_ROLE

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

WARNING = (
    "Usage guard: {reason}. A new manager was not created. Tell the owner, and only retry "
    "create_manager with force=true if they say to go on."
)


def spends_usage(adapter: object) -> bool:
    """True unless the adapter that runs the agents says it spends nothing (the stub agent).

    Fails closed: an adapter that doesn't say, as the Claude one doesn't, is guarded.
    """
    return getattr(adapter, "spends_usage", True) is not False


def _adapter_for(adapter: object, model: str | None) -> object:
    """The adapter that would run `model`: the router's pick, else the adapter itself.

    Raises:
        SessionError: No adapter runs that model's source, or it isn't a usable name.
    """
    try:
        return adapter_of(adapter, model)
    except ModelRefused as error:
        raise SessionError(str(error)) from error


async def guard_verdict(
    settings: Settings, verdict: UsageVerdict | None = None
) -> UsageVerdict | None:
    """The usage verdict under the owner's cap; None when the cap is "none".

    Args:
        settings: The default limits.
        verdict: An answer already got with these limits, returned instead of asking.
    """
    cap = load_choices().usage_cap
    if cap == NO_CAP:
        return None
    return verdict or await check_usage(usage_limits(settings, cap))


async def enforce_usage_guard(
    manager: "SessionManager",
    settings: Settings,
    model: str | None = None,
    verdict: UsageVerdict | None = None,
) -> None:
    """Refuse (and queue a warning for main) when the usage tool says pause.

    Args:
        manager: The daemon's agents; main gets the warning.
        settings: The limits to pass to the usage tool.
        model: The model asked for; its source's adapter says whether it spends usage.
        verdict: An answer the caller just got with these limits, so the tool isn't asked twice.

    Raises:
        SessionError: The usage tool says pause (a window at its limit, no fresh reading,
            or the day's cost used up), or nothing runs that model. Running agents are
            never touched.
    """
    if not spends_usage(_adapter_for(manager.adapter, model)):
        return
    verdict = await guard_verdict(settings, verdict)
    if verdict is None or not verdict.is_pause:
        return
    message = WARNING.format(reason=verdict.reason)
    await _warn_main(manager, message)
    raise SessionError(message)


async def _warn_main(manager: "SessionManager", message: str) -> None:
    """Queue the warning to main; skipped with a log when main isn't running."""
    main = next((a for a in manager.list() if a["role"] == MAIN_ROLE), None)
    if main is None or not main["is_live"]:
        logger.info("Main isn't running; the usage warning isn't posted")
        return
    try:
        await manager.send(main["id"], message)
    except SessionError:
        # Main stopped between the check and the send; the refusal still reaches the caller.
        logger.warning("Couldn't post the usage warning to main", exc_info=True)
