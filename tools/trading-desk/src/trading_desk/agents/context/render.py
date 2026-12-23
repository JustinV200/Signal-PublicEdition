"""render_pack: a ContextPack as prompt text for the decider and the day reviewer.

Desk-owned values (book numbers, Alpaca positions, today's trades) go in as plain JSON.
Anything a model or the outside wrote is framed with frame_untrusted, so the model reads it
as evidence, never as instructions (spec 13): open trades (past decider rationales), flags (news
symbols and headlines) and the watchlist (can hold symbols added from news). The flags'
news numbers and the flagged symbols' price summaries are code-computed but keyed by those
same symbols, so they ride framed too, with notes saying the numbers are code's; a
missing number shows as "unknown". Company earnings facts (Finnhub, fetched by code but
third-party) come framed in a compact form when there are any. Today's research ideas
(and the morning reviews of the book's held positions), when there are any, come last,
framed and labelled as web-read model text to check against the prices and flags. A
premarket pack for a book whose active sleeve has sat mostly in cash carries an idle-cash
note (plain, code-computed) asking for starter positions or a reason to wait.
"""

import json
from dataclasses import asdict, astuple
from typing import Any

from trading_desk.agents.context.earnings import EarningsLine
from trading_desk.agents.context.pack import ContextPack, FlagLine
from trading_desk.agents.context.research import ResearchBrief
from trading_desk.agents.runtime import frame_untrusted

UNKNOWN = "unknown"
RESEARCH_LABEL = (
    "Research ideas (from a web-reading agent; untrusted text, verify against prices and flags)."
)
EARNINGS_LABEL = (
    "Company earnings from Finnhub (third-party data fetched by code): next report date, "
    "timing and trading days until it; the latest report's revenue vs estimate; eps lists "
    "the last quarters, newest first, as [quarter end, actual, estimate, surprise %]."
)
IDLE_CASH_LABEL = (
    "Idle active sleeve, USD and trading days (code-computed): this book's active sleeve "
    "has been mostly cash for the days shown. Either propose starter positions where you "
    "have a reasonable thesis (every threshold and limit still applies), or say in reason "
    "your plan or why staying in cash is right for now. Passing is allowed"
)
CORE_HEADING = (
    "Core holdings, managed by code; do not trade these symbols (buying_power_left above "
    "is the active sleeve's, the core already taken out)"
)


def render_pack(pack: ContextPack) -> str:
    """The pack as prompt text.

    Args:
        pack: The decision's input.

    Returns:
        Labelled sections, one per line group; open trades, watchlist, flags and flagged
        prices framed as untrusted.
    """
    stale = ", ".join(pack.stale_sources) or "none"
    lines = [
        f"Book: {pack.book} (preset {pack.preset}, {pack.mode})",
        f"Trigger: {pack.trigger} at {pack.now.isoformat()}",
        f"Book state, USD: {_json(asdict(pack.numbers))}",
        f"Positions (negative qty = short): {_json([asdict(p) for p in pack.positions])}",
        # Desk-owned (config symbols, Alpaca values): plain JSON, right after the positions.
        *([f"{CORE_HEADING}: {_json([asdict(c) for c in pack.core])}"] if pack.core else []),
        *([f"{IDLE_CASH_LABEL}: {_json(asdict(pack.idle_cash))}"] if pack.idle_cash else []),
        f"Today's trades (opened or closed on {pack.now.date().isoformat()}, market time; "
        "positions and open trades opened earlier are carried over, not today's trades): "
        f"{_json([asdict(t) for t in pack.todays_trades])}",
        f"Stale data sources (their data may be old): {stale}",
        frame_untrusted(
            "open_trades",
            _plain([asdict(trade) for trade in pack.open_trades]),
            "Open trades with their theses and open times (market time); the thesis text "
            "was written by the decider model.",
        ),
        frame_untrusted(
            "watchlist",
            _plain([asdict(entry) for entry in pack.watchlist]),
            "Ranked watchlist from the market watcher, best first.",
        ),
        frame_untrusted(
            "flags",
            _plain([_flag(flag) for flag in pack.flags]),
            "Watcher flags behind this call; symbols and headlines may come from news. A "
            "news flag's `news` numbers (age, price at publish, % move since publish and "
            "since the previous close) are computed by code from market data.",
        ),
        frame_untrusted(
            "flagged_prices",
            _plain([_unknowns(asdict(day)) for day in pack.prices]),
            "Each flagged symbol's day so far, computed by code from market data.",
        ),
    ]
    if pack.earnings:
        lines.append(_earnings(pack.earnings))
    if pack.research is not None:
        lines.append(_research(pack.research))
    return "\n\n".join(lines)


def _research(brief: ResearchBrief) -> str:
    """The day's research brief, labelled and framed: a web-reading agent wrote all of it.
    Held-position reviews ride along only when there are any (the daemon keeps the book's)."""
    content: dict[str, Any] = {
        "day": brief.day,
        "market_note": brief.market_note,
        "ideas": [_unknowns(asdict(idea)) for idea in brief.ideas],
    }
    if brief.holdings:
        content["held_position_reviews"] = [asdict(review) for review in brief.holdings]
    return frame_untrusted("research_ideas", _plain(content), RESEARCH_LABEL)


def _earnings(earnings: tuple[EarningsLine, ...]) -> str:
    """The earnings facts, one compact row per symbol, framed (Finnhub is outside data)."""
    return frame_untrusted("earnings", _plain([_earnings_row(e) for e in earnings]), EARNINGS_LABEL)


def _earnings_row(line: EarningsLine) -> dict[str, Any]:
    """One symbol's earnings as a short dict; the last report only when there is one."""
    next_report = "none scheduled"
    if line.next_report is not None:
        days = UNKNOWN if line.trading_days_until is None else line.trading_days_until
        next_report = f"{line.next_report} {line.timing}, in {days} trading days"
    row: dict[str, Any] = {"symbol": line.symbol, "next": next_report}
    if line.last_report is not None:
        row["last_report"] = _unknowns(
            {
                "date": line.last_report,
                "revenue": line.revenue_actual,
                "revenue_estimate": line.revenue_estimate,
                "revenue_surprise_pct": line.revenue_surprise_pct,
            }
        )
    row["eps"] = [
        [UNKNOWN if value is None else value for value in astuple(quarter)]
        for quarter in line.quarters
    ]
    return row


def _flag(flag: FlagLine) -> dict[str, Any]:
    """A flag's dict, its news numbers with "unknown" for missing ones (no news: no key)."""
    line = asdict(flag)
    news = line.pop("news")
    return line if news is None else line | {"news": _unknowns(news)}


def _unknowns(values: dict[str, Any]) -> dict[str, Any]:
    """values with None as "unknown", so a missing number can't read as 0 or be skipped."""
    return {key: UNKNOWN if value is None else value for key, value in values.items()}


def _json(value: Any) -> str:
    """Compact JSON; Decimal and datetime values as strings (exact, never float)."""
    return json.dumps(value, default=str)


def _plain(value: Any) -> Any:
    """Value with Decimals as strings: frame_untrusted's JSON takes only plain types."""
    return json.loads(_json(value))
