"""Finnhub answers -> EarningsEvent / EpsSurprise, validated at the boundary.

Finnhub is third-party input: every row is checked, numbers become exact Decimals (via
str, never float noise), and a malformed row is skipped (and counted) without dropping
the rest. Only rows for the symbol asked about are kept.
"""

import logging
import math
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from trading_desk.fundamentals.models import (
    AFTER_CLOSE,
    BEFORE_OPEN,
    DURING_MARKET,
    EarningsEvent,
    EpsSurprise,
    surprise_pct,
)

logger = logging.getLogger(__name__)

HOURS = (BEFORE_OPEN, AFTER_CLOSE, DURING_MARKET)


def parse_calendar(answer: Any, symbol: str) -> tuple[EarningsEvent, ...]:
    """/calendar/earnings's answer ({"earningsCalendar": [...]}) as symbol's events.

    Raises:
        ValueError: The answer isn't the expected object (the whole request is bad).
    """
    if not isinstance(answer, dict) or not isinstance(answer.get("earningsCalendar"), list):
        raise ValueError("calendar answer has no earningsCalendar list")
    return _rows(answer["earningsCalendar"], symbol, _event)


def parse_surprises(answer: Any, symbol: str) -> tuple[EpsSurprise, ...]:
    """/stock/earnings's answer (a list; empty for ETFs and unknown symbols).

    Raises:
        ValueError: The answer isn't a list.
    """
    if not isinstance(answer, list):
        raise ValueError("earnings answer isn't a list")
    return _rows(answer, symbol, _surprise)


def _rows[T](
    items: list[Any], symbol: str, convert: Callable[[dict[str, Any], str], T]
) -> tuple[T, ...]:
    """convert each row about symbol; bad rows are skipped with one log line."""
    rows: list[T] = []
    bad = 0
    for item in items:
        if not isinstance(item, dict) or str(item.get("symbol", "")).upper() != symbol:
            continue
        try:
            rows.append(convert(item, symbol))
        except (ValueError, TypeError, LookupError) as error:
            bad += 1
            logger.debug("finnhub %s row skipped: %s", symbol, error)
    if bad:
        logger.warning("finnhub: skipped %d malformed rows for %s", bad, symbol)
    return tuple(rows)


def _event(item: dict[str, Any], symbol: str) -> EarningsEvent:
    """One calendar row. Raises ValueError/TypeError/LookupError when malformed."""
    hour = item.get("hour") or ""
    return EarningsEvent(
        symbol=symbol,
        day=date.fromisoformat(item["date"]),
        hour=hour if hour in HOURS else "",
        eps_estimate=_number(item.get("epsEstimate")),
        eps_actual=_number(item.get("epsActual")),
        revenue_estimate=_number(item.get("revenueEstimate")),
        revenue_actual=_number(item.get("revenueActual")),
    )


def _surprise(item: dict[str, Any], symbol: str) -> EpsSurprise:
    """One surprises row; the % is recomputed from the numbers, not taken on trust."""
    actual, estimate = _number(item.get("actual")), _number(item.get("estimate"))
    return EpsSurprise(
        symbol=symbol,
        period=date.fromisoformat(item["period"]),
        actual=actual,
        estimate=estimate,
        surprise_pct=surprise_pct(actual, estimate),
    )


def _number(value: object) -> Decimal | None:
    """A JSON number as a finite Decimal; None stays None. Raises ValueError otherwise."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"not a number: {value!r}")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"not finite: {value!r}")
    try:
        return Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"not a number: {value!r}") from error
