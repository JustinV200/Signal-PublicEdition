"""The trading page's books, allowlisted: only keys the page shows leave the provider.

`trading-desk books --json` already comes from a daemon that masks secrets, but the page
never relies on that: each book and position is rebuilt from a fixed list of keys, so a
key the tool adds later (an API key id, say) can't reach the browser. A position with a
thesis also carries its reasoning keys (the one-liner and the fields behind it), all cleaned.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.server.tool_pages.frame import clean_text

BOOK_KEYS = (
    "name",
    "mode",
    "preset",
    "paused",
    "halted",
    "last_cycle",
    "last_trigger",
    "last_error",
    "error",
    "equity",
    "day_open_equity",
    "pnl",
    "pnl_pct",
    "buying_power",
)
POSITION_KEYS = (
    "symbol",
    "side",
    "qty",
    "entry",
    "now",
    "unrealized_pl",
    "stop",
    "target",
    "usage_out",
    "reason_line",
    "catalyst",
    "why",
    "risks",
    "exit_plan",
    "sizing",
    "rationale",
    "priced_in",
    "review_note",
    "reasoning_by",
    "horizon",
    "expected_gain_pct",
    "probability",
    "trade_source",
)
CONFIG_BOOK_KEYS = ("name", "mode", "preset", "pot", "set_aside")
CHECK_KEYS = ("words", "fix", "command", "daemon")
MAX_SHORT_TEXT = 300
MAX_LONG_TEXT = 1600
# Free text from the daemon (errors, model-written reasoning): cleaned and capped before it is
# shown. Each key's cap is its most characters.
TEXT_LIMITS: Mapping[str, int] = {
    **dict.fromkeys(
        (
            "last_error",
            "error",
            "reason_line",
            "catalyst",
            "why",
            "sizing",
            "review_note",
            "horizon",
            "trade_source",
            "reasoning_by",
        ),
        MAX_SHORT_TEXT,
    ),
    **dict.fromkeys(("risks", "exit_plan", "rationale", "priced_in"), MAX_LONG_TEXT),
}
SCALARS = (str, int, float, bool, type(None))


def _pick(row: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    """The allowlisted keys of `row` that hold plain values (a dict or list is dropped)."""
    if not isinstance(row, dict):
        return {}
    picked = {key: row[key] for key in keys if key in row and isinstance(row[key], SCALARS)}
    for key, limit in TEXT_LIMITS.items():
        if isinstance(picked.get(key), str):
            picked[key] = clean_text(picked[key], limit)
    return picked


def daemon_book(row: Any) -> dict[str, Any] | None:
    """One `/books` row as the page shows it, or None when it has no name."""
    book = _pick(row, BOOK_KEYS)
    if not isinstance(book.get("name"), str):
        return None
    positions = row.get("positions")
    if isinstance(positions, list):
        book["positions"] = [_pick(p, POSITION_KEYS) for p in positions if isinstance(p, dict)]
    return book


def config_book(row: Any) -> dict[str, Any] | None:
    """One config book (name, mode, preset, pot, set-aside), or None when it has no name."""
    book = _pick(row, CONFIG_BOOK_KEYS)
    return book if isinstance(book.get("name"), str) else None


def build_view(check: dict[str, Any], reply: dict[str, Any]) -> dict[str, Any]:
    """The page's `view` from `check`'s summary and `books --json`'s reply.

    Args:
        check: The parsed `trading-desk check` summary.
        reply: The parsed `trading-desk books --json` reply.
    """
    is_daemon = reply.get("source") == "daemon"
    pick_book = daemon_book if is_daemon else config_book
    rows = reply.get("books")
    books = [book for book in map(pick_book, rows if isinstance(rows, list) else []) if book]
    stale = reply.get("stale_sources")
    error = reply.get("daemon_error")
    return {
        "check": _pick(check, CHECK_KEYS),
        "source": "daemon" if is_daemon else "config",
        "usage_out": is_daemon and reply.get("usage_out") is True,
        "stale_sources": [s for s in stale if isinstance(s, str)] if is_daemon and stale else [],
        "daemon_error": clean_text(error) if isinstance(error, str) else None,
        "books": books,
    }
