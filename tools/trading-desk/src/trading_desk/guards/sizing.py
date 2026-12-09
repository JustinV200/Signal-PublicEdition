"""Max per position (spec 7.1): clip an opening order down to the preset's position cap.

The cap is max_position_pct of book equity, less what the book already holds in the
symbol. If no positive size is left after rounding, the order is rejected.
"""

from dataclasses import replace
from decimal import ROUND_DOWN, Decimal

from trading_desk.config import Preset
from trading_desk.guards.data import BookState, OrderIntent, Reason
from trading_desk.guards.money import percent_of

WHOLE = Decimal(1)
CENTS = Decimal("0.01")
# Alpaca takes fractional share and crypto quantities to 9 decimal places.
FRACTIONAL_QTY_STEP = Decimal("0.000000001")


def _size_step(intent: OrderIntent) -> Decimal:
    """The rounding step for a clipped size, in the intent's own unit."""
    if intent.notional is not None:
        return CENTS
    # Options take whole contracts only; a whole-share equity order stays whole so it keeps
    # its broker-side bracket (spikes.md section 2). Crypto always clips fractionally.
    if intent.asset_class == "option":
        return WHOLE
    if intent.asset_class == "equity" and intent.size == intent.size.to_integral_value():
        return WHOLE
    return FRACTIONAL_QTY_STEP


def clip_size(intent: OrderIntent, max_cost: Decimal) -> Decimal | None:
    """The intent's size scaled (and rounded down) so its cost is at most max_cost.

    Args:
        intent: The order (its est_cost scales with size).
        max_cost: The most it may cost, USD.

    Returns:
        The new size, or None when nothing positive is left.
    """
    if intent.est_cost <= 0 or max_cost <= 0:
        return None
    scaled = intent.size * max_cost / intent.est_cost
    clipped = scaled.quantize(_size_step(intent), rounding=ROUND_DOWN)
    return clipped if clipped > 0 else None


def check_position_size(
    intent: OrderIntent, state: BookState, preset: Preset
) -> tuple[Decimal | None, list[Reason]]:
    """Apply the max-per-position rule to an opening order.

    Args:
        intent: The opening order.
        state: The book snapshot (for equity).
        preset: The book's preset (max_position_pct).

    Returns:
        (new size or None if unchanged, reasons). A clip gives a size and one Reason;
        a rejection gives None and one Reason; a pass gives (None, []).
    """
    pct = preset.max_position_pct
    room = percent_of(state.equity, pct) - intent.position_value
    if intent.est_cost <= room:
        return None, []
    clipped = clip_size(intent, room)
    if clipped is None:
        return None, [Reason("max_per_position", f"no room under the {pct}% position cap")]
    message = f"clipped to {clipped} to stay within the {pct}% position cap (${room} left)"
    return clipped, [Reason("max_per_position", message)]


def resize(intent: OrderIntent, new_size: Decimal) -> OrderIntent:
    """The intent at new_size, its est_cost scaled in proportion.

    Args:
        intent: The original order.
        new_size: The clipped size, in the intent's own unit (above 0).

    Returns:
        A new OrderIntent; the original is unchanged.
    """
    cost = intent.est_cost * new_size / intent.size
    if intent.notional is not None:
        return replace(intent, notional=new_size, est_cost=cost)
    return replace(intent, qty=new_size, est_cost=cost)
