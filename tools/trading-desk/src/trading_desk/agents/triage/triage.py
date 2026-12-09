"""triage(): one Haiku call over a drained flag batch (spec 7.5).

The daemon owns the timer ([cadence] triage_batch_seconds, or overnight_triage_seconds
outside market hours) and calls this with FlagBuffer.drain(). No flags, no call.
"""

import logging
from collections.abc import Awaitable, Callable, Iterable, Sequence
from datetime import UTC, datetime

from trading_desk.agents.runtime import (
    AgentError,
    AgentRequest,
    AgentResult,
    DecisionLog,
    UsageExhausted,
    run_agent,
)
from trading_desk.agents.triage.parse import parse_result
from trading_desk.agents.triage.prompt import SCHEMA, SYSTEM_PROMPT, build_user_content
from trading_desk.agents.triage.result import TriageResult
from trading_desk.config import Models
from trading_desk.watcher import Flag

logger = logging.getLogger(__name__)

# A flag at or above this priority (a held near-stop is 95) must reach the decider even
# if Haiku is down.
HIGH_PRIORITY = 80


def _utc_now() -> datetime:
    """The current UTC time (the default clock)."""
    return datetime.now(UTC)


async def triage(  # noqa: PLR0913 - the spec'd signature plus two test hooks
    flags: Sequence[Flag],
    held: Iterable[str],
    models: Models,
    log: DecisionLog,
    *,
    run: Callable[[AgentRequest, DecisionLog], Awaitable[AgentResult]] = run_agent,
    clock: Callable[[], datetime] = _utc_now,
) -> TriageResult:
    """Triage one batch of flags.

    Args:
        flags: The drained batch, highest priority first.
        held: Symbols currently held (allowed cadence targets).
        models: Settings.models (uses .triage and .call_timeout_seconds).
        log: The decision log.
        run: The model call (fake in tests).
        clock: Current time, for cadence expiries.

    Returns:
        The result. If the call fails (not usage-out) it is a fallback (`is_fallback`)
        and doesn't escalate, except when a
        flag of priority >= HIGH_PRIORITY was in the batch: then it escalates, so a failed
        triage never hides a stop about to fill from the decider.

    Raises:
        UsageExhausted: the daemon runs usage-out handling (spec 7.11).
    """
    if not flags:
        return TriageResult()
    held = tuple(held)
    now = clock()
    request = AgentRequest(
        "triage", models.triage, SYSTEM_PROMPT, build_user_content(flags, held), SCHEMA,
        f"triage-{now.isoformat()}", models.call_timeout_seconds,
    )  # fmt: skip
    try:
        result = await run(request, log)
    except UsageExhausted:
        raise
    except AgentError as error:
        logger.warning("triage call failed: %s", error)
        return _fallback(flags)
    return parse_result(result.output, flags, held, now)


def _fallback(flags: Sequence[Flag]) -> TriageResult:
    """The result when the call failed: escalate only for a high-priority flag."""
    urgent = [f for f in flags if f.priority >= HIGH_PRIORITY]
    if not urgent:
        return TriageResult(is_fallback=True)
    note = f"triage call failed; escalating high-priority flag on {urgent[0].symbol}"
    return TriageResult(escalate=True, reasons=(note,), is_fallback=True)
