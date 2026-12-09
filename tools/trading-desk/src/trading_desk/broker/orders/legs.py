"""split_legs: turn a Proposal into opening/closing legs using Alpaca's actual positions.

is_opening is derived here from what the account holds, never from the model, because
closing orders skip every entry rule. A close is capped at the quantity held; the excess
becomes a separate opening leg (a short, or a buy after covering) that check_order sees as
an entry (guards/README.md), unless the proposal is close-only: then the excess is dropped.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from trading_desk.broker.fields import ZERO, decimal_field, signed_qty, symbol_key
from trading_desk.broker.orders.pricing import notional_cost
from trading_desk.broker.orders.proposal import Proposal

CLOSE = "close"
OPEN = "open"


@dataclass(frozen=True)
class Leg:
    """One order to send.

    Attributes:
        role: CLOSE or OPEN (part of the client_order_id, so each leg gets its own).
        side: The guards' side: "buy", "sell" (a close) or "short" (sell to open).
        is_opening: Derived from positions.
        qty, notional: Exactly one is set.
        est_cost: The leg's cost priced in code (pricing.py), never the model's figure.
        position_value: Market value already held in the symbol the same way (0 if none).
    """

    role: str
    side: str
    is_opening: bool
    qty: Decimal | None
    notional: Decimal | None
    est_cost: Decimal
    position_value: Decimal

    @property
    def alpaca_side(self) -> str:
        """The side Alpaca takes: a short is a sell."""
        return "buy" if self.side == "buy" else "sell"

    def resized(self, new_size: Decimal) -> "Leg":
        """This leg at new_size (its own unit), est_cost scaled in proportion."""
        size = self.qty if self.qty is not None else self.notional
        cost = self.est_cost * new_size / size  # type: ignore[operator]
        if self.qty is not None:
            return replace(self, qty=new_size, est_cost=cost)
        return replace(self, notional=new_size, est_cost=cost)


def split_legs(
    proposal: Proposal, positions: tuple[dict[str, Any], ...], unit_cost: Decimal | None
) -> list[Leg]:
    """The legs to send, closing leg first.

    Args:
        proposal: The decider's order.
        positions: Alpaca's positions for the book (from the fresh snapshot).
        unit_cost: Cost of one unit from pricing.unit_cost; None only for a notional order.

    Returns:
        One or two legs; for a close-only proposal at most the closing leg, and none when
        nothing is held the opposite way.

    Raises:
        ValueError: A notional order that isn't a plain opening buy (a dollar amount can't
            be capped at a held quantity), or a qty order with no unit cost.
    """
    key = symbol_key(proposal.symbol)
    position = next((p for p in positions if symbol_key(p.get("symbol", "")) == key), None)
    held = signed_qty(position) if position else ZERO
    held_value = abs(decimal_field(position, "market_value")) if position else ZERO
    is_buy = proposal.side == "buy"
    if proposal.notional is not None:
        if not is_buy or held < 0:
            raise ValueError("a notional order may only open a buy; close with a qty")
        cost = notional_cost(proposal.notional)
        return [Leg(OPEN, "buy", True, None, proposal.notional, cost, held_value)]
    qty: Decimal = proposal.qty  # type: ignore[assignment]
    if unit_cost is None:
        raise ValueError("a qty order needs a unit cost")
    # Holding the opposite way means this order closes first: buy covers a short, sell a long.
    closable = -held if is_buy else held
    close_qty = min(qty, max(closable, ZERO))
    legs = []
    if close_qty > 0:
        legs.append(
            Leg(CLOSE, proposal.side, False, close_qty, None, close_qty * unit_cost, held_value)
        )
    excess = qty - close_qty
    if excess > 0 and not proposal.close_only:
        # After a flip nothing is held the same way, so the position cap starts from 0.
        same_way_value = held_value if close_qty == 0 else ZERO
        side = "buy" if is_buy else "short"
        legs.append(Leg(OPEN, side, True, excess, None, excess * unit_cost, same_way_value))
    return legs
