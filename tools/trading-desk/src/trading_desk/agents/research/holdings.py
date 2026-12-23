"""parse_holdings: the morning researcher's reviews of held sleeve positions, validated.

The researcher is told which held symbols are agent trades (the sleeve) and must review
each one: new filings, analyst actions, guidance, and whether the thesis still holds. Its
answer is hostile like the rest: a review is kept only for a sleeve symbol it was given,
with every text a capped string and a known thesis status. Never raises.
"""

from collections.abc import Iterable
from typing import Any

from trading_desk.agents.context import THESIS_STATUSES, HoldingReview
from trading_desk.agents.research.fields import allowed_symbol, cap_text, clean_sources
from trading_desk.broker import symbol_key

MAX_REVIEW_CHARS = 400
REVIEW_TEXTS = ("filings", "analyst_actions", "guidance", "note")


def parse_holdings(items: Any, sleeve: Iterable[str]) -> tuple[HoldingReview, ...]:
    """One review per sleeve symbol, in the model's order.

    Args:
        items: The answer's "holdings" value (anything; a non-list gives no reviews).
        sleeve: The held agent-trade symbols the researcher was given (desk spelling).

    Returns:
        The valid reviews; a second review of the same symbol is dropped.
    """
    if not isinstance(items, list):
        return ()
    allowed = {symbol_key(symbol): symbol for symbol in sleeve}
    reviews: dict[str, HoldingReview] = {}
    for item in items:
        review = _review(item, allowed)
        if review is not None and review.symbol not in reviews:
            reviews[review.symbol] = review
    return tuple(reviews.values())


def _review(item: Any, allowed: dict[str, str]) -> HoldingReview | None:
    """One valid review, or None when a field is missing or mistyped."""
    if not isinstance(item, dict):
        return None
    symbol = allowed_symbol(item.get("symbol"), allowed)
    status = item.get("thesis_status")
    texts = [item.get(name) for name in REVIEW_TEXTS]
    if symbol is None or status not in THESIS_STATUSES:
        return None
    if not all(isinstance(text, str) for text in texts):
        return None
    filings, analysts, guidance, note = (cap_text(text, MAX_REVIEW_CHARS) for text in texts)
    sources = clean_sources(item.get("sources"))
    return HoldingReview(symbol, filings, analysts, guidance, status, note, sources)
