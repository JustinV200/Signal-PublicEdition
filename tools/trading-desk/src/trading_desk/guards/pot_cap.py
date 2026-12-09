"""Pot cap (spec 7.2): code, not the model, decides how much a book may still spend."""

from decimal import Decimal

from trading_desk.guards.data import BookState, OrderIntent, Reason


def pot_cap(state: BookState) -> Decimal:
    """min(Alpaca buying power, pot + realized P&L - set-aside - open cost), never below zero.

    Open cost is subtracted so money already in positions or pending orders can't be
    spent twice (which would eat into the set-aside).

    Args:
        state: The book snapshot.

    Returns:
        The most one opening order may cost, exact USD.
    """
    room = state.pot + state.realized_pnl - state.set_aside - state.open_cost
    cap = min(state.buying_power, room)
    return max(cap, Decimal(0))


def check_pot_cap(intent: OrderIntent, state: BookState) -> list[Reason]:
    """Reject an opening order costing more than the pot cap; exactly at the cap passes.

    Args:
        intent: The order (est_cost includes fees and slippage).
        state: The book snapshot.

    Returns:
        One Reason when over the cap, else an empty list.
    """
    cap = pot_cap(state)
    if intent.est_cost <= cap:
        return []
    return [Reason("pot_cap", f"order costs ${intent.est_cost} but the pot cap is ${cap}")]
