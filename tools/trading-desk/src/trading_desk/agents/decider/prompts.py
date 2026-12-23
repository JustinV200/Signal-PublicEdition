"""The decider's instructions, answer schemas and revise-round prompt (spec 7.6, 7.16).

run_agent appends the untrusted-data rule and the JSON key list to the system prompt; the
trade item shape is spelled out here because the schema only checks top-level keys.
SYSTEM_PROMPT is shared by every book; decide.py appends the book's stance (stance.py) and,
while on-demand research is offered, RESEARCH_PARAGRAPH; decide_prompt then also adds
RESEARCH_NUDGE to the first-round user prompt.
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
    '"close_only": bool, "through_earnings": bool, "thesis": {"expected_gain_pct": number, '
    '"stop": number, "target": number, "probability": number 0-1, "horizon": str, '
    '"rationale": str, "priced_in": str, "catalyst": str, "why": str, "risks": str, '
    '"exit_plan": str, "sizing": str, "usage_out": "sell"|"hold"}}. usage_out is what code '
    "does with the position if Claude usage runs out while it's open: sell closes it, hold "
    "keeps its stop and target. close_only true means the order only reduces a held position "
    "(needs qty; never opens). priced_in is required unless close_only: why this edge is not "
    "already in the price, citing the flag's move since the news and since the previous "
    "close; a trade without it is dropped. catalyst, why, risks, exit_plan and sizing are for "
    "the owner, who is not a trader: plain words, no jargon. catalyst: one short line, the "
    'event or setup behind the trade with its date when known, or "none" when there is '
    "none. why: one short line, why buy or sell now. risks: what would prove the trade "
    "wrong. exit_plan: when you'd take profit or cut it, besides the stop and target. "
    "sizing: why this size (say starter when it is one). Keep catalyst and why under 100 "
    "characters each. Code blocks a new entry in a stock that reports "
    "earnings within the next 2 trading days (see the earnings section) unless "
    "through_earnings is true: set it only when you mean to hold through the report, and say "
    "why in the rationale. Closes are never blocked."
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
    "pass.\n"
    "Scale in rather than all at once. When this book's stance allows a trade and you have "
    "a reasonable thesis but no strong catalyst, you may open a starter position at about "
    "a third of the size you'd otherwise use, and say it is a starter in the rationale. "
    "Add to it in later tranches only while the thesis holds, each add its own trade with "
    "its own reason. A starter still needs a full thesis that meets every threshold and "
    "limit; it is never a reason to buy something you don't believe in.\n" + TRADE_SHAPE
)

DECIDE_INSTRUCTIONS = (
    "Propose this book's trades now. For the eod trigger, also write daily_summary: the "
    "day's trades, P&L and lessons in a few sentences; otherwise daily_summary is an empty "
    "string. Report today's trades only from the pack's today's trades list; positions and "
    "open trades opened on an earlier day are carried over, so call them held, never "
    "today's trades. An empty list means no trades today. Always add reason: one line on "
    "why you traded or, when trades is empty, why you passed."
)
DECIDE_SPEC = RoleSpec(ROLE, SYSTEM_PROMPT, {"trades": list, "daily_summary": str})
# Added to DECIDE_INSTRUCTIONS while research is offered, so "now" doesn't read as "skip it".
RESEARCH_NUDGE = (
    " Before deciding, if anything you'd cite as unknown (a data print, why something moved, "
    "how far a move has run, a pending event, news on a symbol) could change this decision, "
    "ask for research instead."
)

# Appended to the decider's system prompt while on-demand research is wired and still on
# offer (agents.review.research_rounds withdraws it after a round of only repeats).
RESEARCH_PARAGRAPH = (
    "Use web research liberally before deciding: add an optional key research, a list of "
    '{"symbol": str or null, "question": str}. Asking is the default whenever a fact that '
    "could change the decision is unknown, stale or assumed: a just-released data print "
    "(CPI, jobs, FOMC) and how the market took it, the cause of a big move, how far a news "
    "move has already run, a pending catalyst or event, news on a held or candidate symbol, "
    "analyst or earnings context. "
    "Never pass or trade while citing an unknown a question could answer: ask first. Where "
    "the rules above or your stance say to pass because you can't tell something (such as "
    "how far a move has run), ask first; passing stays the normal answer once you have the "
    "facts and still see no edge. Ask "
    "several questions in one round (they run in parallel) and follow up in later rounds "
    "as needed; there is no limit, and asking is cheap next to a wrong decision. Make each "
    "question specific and answerable (name the symbol, event and date). When you ask, the "
    "trades in that same answer are ignored and you are asked again with all the findings "
    "so far. Don't repeat a question: one already asked gets the same answer back, an "
    '"unavailable" one included (it isn\'t retried; rephrase it to try again). Leave '
    "research out only when nothing you could learn would change the decision."
)

REVISE_INSTRUCTIONS = (
    "A reviewer rejected the trades below, each with its reason. Return a revised version "
    "of any you still want (at most one per rejected trade); leave a trade out to withdraw "
    "it. This is the only revise round: a trade rejected again is dropped."
)
REVISE_SPEC = RoleSpec(ROLE, SYSTEM_PROMPT, {"trades": list})


def decide_prompt(pack_text: str, can_research: bool = False) -> str:
    """The first-round user prompt: the rendered context pack plus the ask (with
    RESEARCH_NUDGE while research is offered)."""
    ask = DECIDE_INSTRUCTIONS + (RESEARCH_NUDGE if can_research else "")
    return f"{pack_text}\n\n{ask}"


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
