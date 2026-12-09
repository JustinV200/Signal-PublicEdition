"""build_order_body: the POST /v2/orders JSON for one leg (spikes.md section 2).

A broker-side bracket (stop + target) only for an opening whole-share equity order in
regular hours; Alpaca has no bracket for options or crypto, fractional brackets are
unconfirmed, and brackets can't run in extended hours. Every other opening order is sent
simple and flagged so the caller watches its stop and target in code (spec 7.6).
time_in_force is always one Alpaca allows for the asset (crypto gtc; options day;
fractional, notional and extended-hours day). Amounts go as exact decimal strings.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from trading_desk.broker.orders.legs import Leg
from trading_desk.broker.orders.proposal import Proposal

# A bracket's exits must outlive the day it was opened, so brackets are good-till-canceled.
BRACKET_TIF = "gtc"
# Crypto takes only gtc or ioc.
CRYPTO_TIF = "gtc"
# Options, fractional and notional orders, extended hours and plain equity orders.
DAY_TIF = "day"


@dataclass(frozen=True)
class OrderBody:
    """The request to send and what protects the position afterwards.

    Attributes:
        body: The JSON for POST /v2/orders.
        is_bracket: Alpaca holds the stop and target.
        needs_code_watch: An opening order without a bracket: the caller must watch its
            stop and target in code (unprotected while the PC is off, spec section 14).
    """

    body: dict[str, Any]
    is_bracket: bool
    needs_code_watch: bool


def build_order_body(proposal: Proposal, leg: Leg, client_order_id: str) -> OrderBody:
    """Build the request for one leg.

    Args:
        proposal: The decider's order (symbol, type, limit, stop/target, hours).
        leg: The leg to send (side, size, opening or closing).
        client_order_id: The leg's fixed id.

    Returns:
        The request and its protection flags.

    Raises:
        ValueError: A combination Alpaca refuses: extended hours on anything but an equity
            limit order, a notional order that isn't market, or a stop/target on the wrong
            side of each other for the direction.
    """
    _check_combination(proposal, leg)
    is_bracket = _is_bracket(proposal, leg)
    body: dict[str, Any] = {
        "symbol": proposal.symbol,
        "side": leg.alpaca_side,
        "type": proposal.order_type,
        "time_in_force": BRACKET_TIF if is_bracket else _simple_tif(proposal),
        "client_order_id": client_order_id,
    }
    if leg.qty is not None:
        body["qty"] = _text(leg.qty)
    else:
        body["notional"] = _text(leg.notional)  # type: ignore[arg-type]
    if proposal.limit_price is not None:
        body["limit_price"] = _text(proposal.limit_price)
    if proposal.extended_hours:
        body["extended_hours"] = True
    if is_bracket:
        body["order_class"] = "bracket"
        body["take_profit"] = {"limit_price": _text(proposal.target)}
        body["stop_loss"] = {"stop_price": _text(proposal.stop)}
    return OrderBody(body, is_bracket, needs_code_watch=leg.is_opening and not is_bracket)


def _is_bracket(proposal: Proposal, leg: Leg) -> bool:
    """Opening, not core (no stop to hold), equity, a whole-share qty, and regular hours."""
    is_whole = leg.qty is not None and leg.qty == leg.qty.to_integral_value()
    return (
        leg.is_opening
        and not proposal.is_core
        and proposal.asset_class == "equity"
        and is_whole
        and not proposal.extended_hours
    )


def _simple_tif(proposal: Proposal) -> str:
    """time_in_force for a non-bracket order."""
    return CRYPTO_TIF if proposal.asset_class == "crypto" else DAY_TIF


def _check_combination(proposal: Proposal, leg: Leg) -> None:
    """Raise ValueError for an order Alpaca would refuse (see build_order_body)."""
    is_equity_limit = proposal.asset_class == "equity" and proposal.order_type == "limit"
    if proposal.extended_hours and not is_equity_limit:
        raise ValueError("extended hours needs an equity limit order")
    if leg.notional is not None and proposal.order_type != "market":
        raise ValueError("a notional order must be a market order")
    if not leg.is_opening or proposal.is_core:
        # A close has no exits to order; a core buy has none at all (held, not traded).
        return
    # A long exits below at the stop and above at the target; a short the other way round.
    is_ordered = (
        proposal.stop < proposal.target if leg.side == "buy" else proposal.stop > proposal.target
    )
    if not is_ordered:
        raise ValueError(
            f"stop {proposal.stop} and target {proposal.target} are on the wrong sides"
        )


def _text(amount: Decimal) -> str:
    """A Decimal as a plain decimal string (never exponent form like 1E+1)."""
    return format(amount, "f")
