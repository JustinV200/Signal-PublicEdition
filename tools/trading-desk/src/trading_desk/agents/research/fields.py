"""Shared checks for the researchers' answers: symbols, source URLs and capped text.

Everything a researcher writes came from a model that read the web, so each field is
checked here before parse.py, holdings.py or ask.py keep it. None of these raise.
"""

import re
from typing import Any

from trading_desk.broker import symbol_key

MAX_SOURCES = 5
MAX_URL_CHARS = 300
# Tickers ("AAPL", "BRK.B") and crypto pairs ("BTC/USD"), checked before the allow-list match.
SYMBOL_PATTERN = re.compile(r"[A-Z0-9.]{1,10}(/[A-Z0-9]{1,10})?")
URL_PATTERN = re.compile(r"https?://\S+")


def allowed_symbol(value: Any, allowed: dict[str, str]) -> str | None:
    """The allowed spelling of value, or None if it's malformed or not allowed.

    Args:
        value: The model's symbol (any JSON value).
        allowed: symbol_key -> the desk's spelling.
    """
    if not isinstance(value, str):
        return None
    text = value.strip().upper()
    if not SYMBOL_PATTERN.fullmatch(text):
        return None
    return allowed.get(symbol_key(text))


def clean_sources(value: Any) -> tuple[str, ...]:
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


def cap_text(text: str, limit: int) -> str:
    """text stripped and cut to limit characters."""
    return text.strip()[:limit]
