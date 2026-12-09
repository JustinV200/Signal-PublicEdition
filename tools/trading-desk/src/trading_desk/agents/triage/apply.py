"""Apply a TriageResult's cadence requests to the Watcher."""

from trading_desk.agents.triage.result import TriageResult
from trading_desk.watcher import Watcher


def apply_cadence(result: TriageResult, watcher: Watcher) -> list[str]:
    """Call watcher.add_symbol for each request.

    Returns:
        One "SYMBOL: reason" line per refused request, for the daemon to log.
    """
    refusals = []
    for request in result.cadence:
        reason = watcher.add_symbol(request.symbol, request.until)
        if reason is not None:
            refusals.append(f"{request.symbol}: {reason}")
    return refusals
