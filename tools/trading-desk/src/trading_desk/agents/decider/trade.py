"""ProposedTrade and Thesis: one decider trade as code holds it after parsing (spec 7.6).

The broker Proposal carries what's sent; the Thesis carries what's journaled with it
(theses table) and what the usage-out executor acts on. trade_view is the one shape both
the day reviewer and the revise round see, so neither ever reads the decider's raw text.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from trading_desk.broker import Proposal

USAGE_OUT_SELL = "sell"
USAGE_OUT_HOLD = "hold"
USAGE_OUT_ACTIONS = (USAGE_OUT_SELL, USAGE_OUT_HOLD)
# A trade's source tag before code sets it from the decision's trigger and flags
# (agents.review.trade_source); also what migration 0005 gives older trades rows.
SOURCE_UNKNOWN = "unknown"


@dataclass(frozen=True)
class Thesis:
    """Why the trade, and what to do with it if Claude usage runs out.

    Attributes:
        expected_gain_pct: The decider's expected gain, % of the position (also its EV).
        stop, target: Exit prices (also on the Proposal, for the bracket).
        probability: Win probability, 0-1.
        horizon: e.g. "intraday", "2 weeks".
        rationale: The decider's reasoning, a few sentences.
        usage_out: USAGE_OUT_SELL or USAGE_OUT_HOLD (spec 7.11).
        priced_in: Why the edge isn't already in the price, citing the pack's move since
            the news and since the previous close. Required for anything that may open a
            position; "" only on a close-only trade.
        catalyst, why, risks, exit_plan, sizing: The decider's short plain fields for the
            owner (reasoning.py). Display only: "" when it gave none, never a reason to
            drop the trade.
    """

    expected_gain_pct: float
    stop: Decimal
    target: Decimal
    probability: float
    horizon: str
    rationale: str
    usage_out: str
    priced_in: str = ""
    catalyst: str = ""
    why: str = ""
    risks: str = ""
    exit_plan: str = ""
    sizing: str = ""


@dataclass(frozen=True)
class ProposedTrade:
    """A validated decider trade.

    Attributes:
        proposal: What the broker places (its proposal_id is unique per decision).
        thesis: What's journaled with it.
        call_id: The decision-log id of the decider call that proposed it (log_orders key).
        source: What started it (news, big_move, ..., see agents.review.trade_source). Set
            by code after review, never by the model; SOURCE_UNKNOWN until then.
        through_earnings: The decider's acknowledgement that this entry will hold through
            an earnings report within the next 2 trading days; without it code blocks
            such an entry (agents.execution).
        review_note: The day reviewer's verdict reason for this order once approved; set by
            agents.review, never by the model.
    """

    proposal: Proposal
    thesis: Thesis
    call_id: str
    source: str = SOURCE_UNKNOWN
    through_earnings: bool = False
    review_note: str = ""


def trade_view(trade: ProposedTrade) -> dict[str, Any]:
    """The trade as the reviewer and the revise round see it: order fields plus thesis.

    Decimals become strings so the JSON stays exact.
    """
    proposal, thesis = trade.proposal, trade.thesis
    order = {
        "proposal_id": proposal.proposal_id,
        "symbol": proposal.symbol,
        "asset_class": proposal.asset_class,
        "side": proposal.side,
        "qty": proposal.qty,
        "notional": proposal.notional,
        "order_type": proposal.order_type,
        "limit_price": proposal.limit_price,
        "extended_hours": proposal.extended_hours,
        "close_only": proposal.close_only,
        "through_earnings": trade.through_earnings,
    }
    return {key: _plain(value) for key, value in order.items()} | {
        "thesis": {key: _plain(value) for key, value in vars(thesis).items()}
    }


def _plain(value: object) -> object:
    """Decimal as its exact string; everything else unchanged."""
    return format(value, "f") if isinstance(value, Decimal) else value
