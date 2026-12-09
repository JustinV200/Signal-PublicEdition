"""parse_brief: the researcher's checked JSON into a ResearchBrief, malformed ideas dropped.

The researcher read the web, so its answer is treated as hostile: an idea is kept only if
its symbol is on the configured watchlists (shortcut: the watchlists are the whole
research universe; widen it once the decider can price symbols it doesn't stream), every
field has the right type and range, and each text is capped. Never raises.
"""

import math
import re
from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from trading_desk.agents.context import ResearchBrief, ResearchIdea
from trading_desk.agents.research.prompt import HORIZONS, MAX_IDEAS, SIDES
from trading_desk.broker import symbol_key

MAX_TEXT_CHARS = 500
MAX_NOTE_CHARS = 800
MAX_SOURCES = 5
MAX_URL_CHARS = 300
# Tickers ("AAPL", "BRK.B") and crypto pairs ("BTC/USD"), checked before the watchlist match.
SYMBOL_PATTERN = re.compile(r"[A-Z0-9.]{1,10}(/[A-Z0-9]{1,10})?")
URL_PATTERN = re.compile(r"https?://\S+")
TEXT_FIELDS = ("thesis", "catalyst", "why_not_priced_in", "entry_note")


def parse_brief(output: dict[str, Any], day: date, watchlist: Iterable[str]) -> ResearchBrief:
    """Build the day's brief from a schema-checked answer.

    Args:
        output: The answer ({"ideas": list, "market_note": str}, types already checked).
        day: The trading day it is for.
        watchlist: Every allowed symbol (stocks and crypto, as configured).

    Returns:
        At most MAX_IDEAS valid ideas, one per symbol, in the model's order.
    """
    allowed = {symbol_key(symbol): symbol for symbol in watchlist}
    ideas: dict[str, ResearchIdea] = {}
    for item in output["ideas"]:
        idea = _idea(item, allowed)
        if idea is not None and idea.symbol not in ideas:
            ideas[idea.symbol] = idea
        if len(ideas) == MAX_IDEAS:
            break
    note = _cap(output["market_note"], MAX_NOTE_CHARS)
    return ResearchBrief(day, note, tuple(ideas.values()))


def _idea(item: Any, allowed: dict[str, str]) -> ResearchIdea | None:
    """One valid idea, or None when any field is missing, mistyped or out of range."""
    if not isinstance(item, dict):
        return None
    symbol = _symbol(item.get("symbol"), allowed)
    texts = [item.get(name) for name in TEXT_FIELDS]
    side, horizon = item.get("side"), item.get("horizon")
    confidence = _confidence(item.get("confidence"))
    stop, target = _price(item.get("stop")), _price(item.get("target"))
    if symbol is None or side not in SIDES or horizon not in HORIZONS or confidence is None:
        return None
    if not all(isinstance(text, str) for text in texts) or not texts[0].strip():
        return None
    if stop is False or target is False:
        return None
    thesis, catalyst, why_not, entry = (_cap(text, MAX_TEXT_CHARS) for text in texts)
    sources = _sources(item.get("sources"))
    return ResearchIdea(
        symbol, side, thesis, catalyst, why_not, entry, stop, target, horizon, confidence, sources
    )  # fmt: skip


def _symbol(value: Any, allowed: dict[str, str]) -> str | None:
    """The watchlist spelling of value, or None if it's malformed or not on a watchlist."""
    if not isinstance(value, str):
        return None
    text = value.strip().upper()
    if not SYMBOL_PATTERN.fullmatch(text):
        return None
    return allowed.get(symbol_key(text))


def _confidence(value: Any) -> float | None:
    """A 0-1 number (a JSON true is not one), else None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) and 0 <= value <= 1 else None


def _price(value: Any) -> Decimal | None | bool:
    """A positive finite price, None when absent, or False when present but invalid."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return False
    try:
        price = Decimal(str(value).strip())
    except InvalidOperation:
        return False
    return price if price.is_finite() and price > 0 else False


def _sources(value: Any) -> tuple[str, ...]:
    """Up to MAX_SOURCES http(s) URLs; anything else is skipped."""
    if not isinstance(value, list):
        return ()
    urls = [
        url.strip()
        for url in value
        if isinstance(url, str) and len(url.strip()) <= MAX_URL_CHARS
        and URL_PATTERN.fullmatch(url.strip())
    ]  # fmt: skip
    return tuple(urls[:MAX_SOURCES])


def _cap(text: str, limit: int) -> str:
    """text stripped and cut to limit characters."""
    return text.strip()[:limit]
