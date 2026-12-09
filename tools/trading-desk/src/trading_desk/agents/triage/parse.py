"""Turn the model's checked JSON into a TriageResult, dropping malformed items (never raises).

The model can't invent symbols to stream: a cadence symbol must be in the batch's flags or
the held list (matched with symbol_key, so BTC/USD equals BTCUSD).
"""

import math
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any

from trading_desk.agents.triage.prompt import MAX_CADENCE_MINUTES, MIN_CADENCE_MINUTES
from trading_desk.agents.triage.result import CadenceRequest, TriageResult
from trading_desk.broker import symbol_key
from trading_desk.watcher import Flag


def parse_result(
    output: dict[str, Any], flags: Sequence[Flag], held: Iterable[str], now: datetime
) -> TriageResult:
    """Build the result from a schema-checked answer; bad cadence/kg items are skipped."""
    known = {symbol_key(s): s for s in [*held, *(f.symbol for f in flags)]}
    reason = output["reason"].strip()
    return TriageResult(
        escalate=output["escalate"],
        reasons=(reason,) if reason else (),
        cadence=tuple(_cadence(output["cadence"], known, now)),
        kg_writes=tuple(
            item.strip() for item in output["kg_writes"] if isinstance(item, str) and item.strip()
        ),
    )


def _cadence(items: list[Any], known: dict[str, str], now: datetime) -> list[CadenceRequest]:
    """Valid cadence items only; minutes are clamped to the allowed range."""
    requests = []
    for item in items:
        if not isinstance(item, dict):
            continue
        symbol, minutes = item.get("symbol"), item.get("minutes")
        # bool is an int subclass; a JSON true is not a duration.
        if not isinstance(symbol, str) or isinstance(minutes, bool):
            continue
        if not isinstance(minutes, int | float) or symbol_key(symbol) not in known:
            continue
        # Clamp first: isfinite overflows on a huge int. Then drop NaN (json.loads accepts it).
        clamped = min(max(minutes, MIN_CADENCE_MINUTES), MAX_CADENCE_MINUTES)
        if not math.isfinite(clamped):
            continue
        requests.append(CadenceRequest(known[symbol_key(symbol)], now + timedelta(minutes=clamped)))
    return requests
