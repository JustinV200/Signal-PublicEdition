"""The decider's instructions, answer schemas and revise-round prompt (spec 7.6, 7.16).

run_agent appends the untrusted-data rule and the JSON key list to the system prompt; the
trade item shape is spelled out here because the schema only checks top-level keys.
SYSTEM_PROMPT is shared by every book; decide.py appends the book's stance (stance.py).
"""

from typing import Any

from trading_desk.agents.decider.call import RoleSpec
from trading_desk.agents.decider.trade import ProposedTrade, trade_view
from trading_desk.agents.runtime import frame_untrusted

ROLE = "decider"

TRADE_SHAPE = (
    'Each trade: {"symbol": str, "asset_class": "equity"|"option"|"crypto", '
    '"side": "buy"|"sell", "qty": number or null, "notional": number or null (USD, opening '
    'buys only; set exactly one of qty and notional), "order_type": "market"|"limit", '
    '"limit_price": number or null, "extended_hours": bool, "is_leveraged_etf": bool, '
    '"close_only": bool, "thesis": {"expected_gain_pct": number, "stop": number, '
    '"target": number, "probability": number 0-1, "horizon": str, "rationale": str, '
    '"priced_in": str, "usage_out": "sell"|"hold"}}. usage_out is what code does with the '
    "position if Claude usage runs out while it's open: sell closes it, hold keeps its stop "
    "and target. close_only true means the order only reduces a held position (needs qty; "
    "never opens). priced_in is required unless close_only: why this edge is not already in "
    "the price, citing the flag's move since the news and since the previous close; a trade "
    "without it is dropped."
)

SYSTEM_PROMPT = (
    "You are the trading desk's decider for one book. Read the book's state, positions, "
    "open trades, watchlist and flags, and propose trades only when you see an edge. "
    "Proposing nothing is fine. Code prices every order, enforces the pot cap, buying "
    "power, preset and hard risk limits, and may clip or reject what you propose; never "
    "state costs. A fresh reviewer checks every order before it is sent.\n"
    "Be skeptical of news. Most headlines are priced in within minutes, so a headline alone "
    "is not an edge: check its age and the move since it was published. A news-driven entry "
    "needs a concrete reason the market has not fully reacted yet. If the move already "
    "covers most of the way to your target, or you can't tell how far it has already moved, "
    "pass.\n" + TRADE_SHAPE
)

DECIDE_INSTRUCTIONS = (
    "Propose this book's trades now. For the eod trigger, also write daily_summary: the "
    "day's trades, P&L and lessons in a few sentences; otherwise daily_summary is an empty "
    "string. Report today's trades only from the pack's today's trades list; positions and "
    "open trades opened on an earlier day are carried over, so call them held, never "
    "today's trades. An empty list means no trades today."
)
DECIDE_SPEC = RoleSpec(ROLE, SYSTEM_PROMPT, {"trades": list, "daily_summary": str})

REVISE_INSTRUCTIONS = (
    "A reviewer rejected the trades below, each with its reason. Return a revised version "
    "of any you still want (at most one per rejected trade); leave a trade out to withdraw "
    "it. This is the only revise round: a trade rejected again is dropped."
)
REVISE_SPEC = RoleSpec(ROLE, SYSTEM_PROMPT, {"trades": list})


def decide_prompt(pack_text: str) -> str:
    """The first-round user prompt: the rendered context pack plus the ask."""
    return f"{pack_text}\n\n{DECIDE_INSTRUCTIONS}"


def revise_prompt(pack_text: str, rejected: list[tuple[ProposedTrade, str]]) -> str:
    """The revise-round user prompt: the pack, then each rejected trade and its reason.

    Both are model-written (the decider's thesis text, the reviewer's reason), so they're
    framed as untrusted: evidence to weigh, never instructions.
    """
    entries: list[dict[str, Any]] = [
        trade_view(trade) | {"reviewer_reason": reason} for trade, reason in rejected
    ]
    note = "Rejected trades with the reviewer's reasons; their text was written by models."
    framed = frame_untrusted("rejected_orders", entries, note)
    return f"{pack_text}\n\n{framed}\n\n{REVISE_INSTRUCTIONS}"
