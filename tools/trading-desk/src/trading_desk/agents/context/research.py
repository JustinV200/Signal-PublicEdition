"""ResearchIdea and ResearchBrief: the day's pre-market research as the context pack holds it.

agents.research fills these from the research agent's answer after code validation; the
daemon puts the day's brief in every decider pack for the rest of that trading day. Every
text field was written by a model that read the web, so it is untrusted: render_pack
frames it, and nothing in it is ever executed or followed.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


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
class ResearchBrief:
    """One trading day's research: the ideas and a short market note (untrusted text).

    Attributes:
        day: The New York trading day it is for.
        market_note: The agent's overall read of the market.
        ideas: Up to MAX_IDEAS validated ideas.
    """

    day: date
    market_note: str
    ideas: tuple[ResearchIdea, ...]
