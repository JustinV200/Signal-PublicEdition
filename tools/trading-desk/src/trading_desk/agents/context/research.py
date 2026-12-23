"""ResearchIdea, HoldingReview and ResearchBrief: the day's pre-market research as the
context pack holds it.

agents.research fills these from the research agent's answer after code validation; the
daemon puts the day's brief in every decider pack for the rest of that trading day. Every
text field was written by a model that read the web, so it is untrusted: render_pack
frames it, and nothing in it is ever executed or followed.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

# A held position's thesis after the morning review.
THESIS_STATUSES = ("holds", "weakened", "broken", "unclear")


@dataclass(frozen=True)
class ResearchIdea:
    """One validated trade idea (symbol checked against the watchlists; text capped).

    Attributes:
        symbol: The watchlist spelling of the symbol.
        side: "long" or "short".
        thesis, catalyst, why_not_priced_in, entry_note: The agent's reasoning (untrusted).
        stop, target: Suggested price levels, if given (positive).
        horizon: "day", "swing" or "long".
        confidence: 0-1, the agent's own estimate.
        sources: http(s) URLs it cites.
    """

    symbol: str
    side: str
    thesis: str
    catalyst: str
    why_not_priced_in: str
    entry_note: str
    stop: Decimal | None
    target: Decimal | None
    horizon: str
    confidence: float
    sources: tuple[str, ...]


@dataclass(frozen=True)
class HoldingReview:
    """The morning researcher's check on one held agent (sleeve) position (text capped).

    Attributes:
        symbol: The held symbol, as the desk streams it (checked against the sleeve list).
        filings: New filings since the position opened, or "none found".
        analyst_actions: Analyst up/downgrades and target changes.
        guidance: Company guidance changes.
        thesis_status: One of THESIS_STATUSES: does the reason to hold still stand.
        note: A sentence on why.
        sources: http(s) URLs it cites.
    """

    symbol: str
    filings: str
    analyst_actions: str
    guidance: str
    thesis_status: str
    note: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class ResearchBrief:
    """One trading day's research: the ideas and a short market note (untrusted text).

    Attributes:
        day: The New York trading day it is for.
        market_note: The agent's overall read of the market.
        ideas: Up to MAX_IDEAS validated ideas.
        holdings: One review per held sleeve position (the pack keeps only its book's).
    """

    day: date
    market_note: str
    ideas: tuple[ResearchIdea, ...]
    holdings: tuple[HoldingReview, ...] = ()
