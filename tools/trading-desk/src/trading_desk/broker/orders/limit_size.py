"""limit_size: turn a notional limit order into a qty limit order.

Alpaca refuses a dollar-sized limit order but accepts a fractional qty one, so place()
sizes it in units before the order is split into legs.
"""

from dataclasses import replace
from decimal import ROUND_DOWN, Decimal

from trading_desk.broker.orders.proposal import Proposal

QTY_STEP = Decimal("0.000000001")  # Alpaca takes up to 9 decimal places of qty


def as_qty_limit(proposal: Proposal) -> Proposal:
    """A notional limit proposal as the same order sized in units (notional / limit).

    Rounds down so the cost never exceeds the decider's dollars. Returns the proposal
    unchanged unless it is a buy with notional and limit_price both set (split_legs keeps
    refusing notional sells). A buy covering a short is normal qty behaviour, and no
    shorts exist below $2k books anyway.

    Raises:
        ValueError: The size rounds to zero.
    """
    if proposal.side != "buy" or proposal.notional is None or proposal.limit_price is None:
        return proposal
    qty = (proposal.notional / proposal.limit_price).quantize(QTY_STEP, rounding=ROUND_DOWN)
    if qty <= 0:
        raise ValueError("notional is too small to buy any units at the limit price")
    return replace(proposal, qty=qty, notional=None)
