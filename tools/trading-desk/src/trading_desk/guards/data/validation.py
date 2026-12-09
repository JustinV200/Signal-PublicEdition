"""Input validation for OrderIntent and BookState (inputs.py): bad inputs fail closed.

Every check here guards a way a wrong value could loosen a cap: float money, a negative
exposure or open cost, an understated notional cost, a fractional option or short.
Failures raise ValueError, since they are caller bugs, not trading decisions.
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trading_desk.guards.data.inputs import BookState, OrderIntent

ASSET_CLASSES = ("equity", "option", "crypto")
# "short" opens a short; covering one is "buy" with is_opening False.
SIDES = ("buy", "sell", "short")
MAX_OPTIONS_LEVEL = 3
# Must be above 0: a zero pot can't trade, and a zero day-open or peak equity would make
# the daily-loss and drawdown limits impossible to trip.
POSITIVE_STATE_MONEY = ("pot", "day_open_equity", "peak_equity")
# BookState money fields that must be 0 or more (realized_pnl may be negative; see
# POSITIVE_STATE_MONEY for the ones that must be above 0).
NON_NEGATIVE_STATE_MONEY = (
    "set_aside",
    "equity",
    "buying_power",
    "non_marginable_buying_power",
    "options_buying_power",
    "open_cost",
    "options_premium_held",
    "margin_short_exposure",
)


def require_decimal(name: str, value: object, is_non_negative: bool = False) -> Decimal:
    """value as a finite Decimal, refusing floats, ints and bools (money must be exact).

    Raises:
        ValueError: Not a finite Decimal, or negative when is_non_negative.
    """
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal, got {value!r}")
    if is_non_negative and value < 0:
        raise ValueError(f"{name} must not be negative, got {value}")
    return value


def require_int(name: str, value: object, low: int, high: int | None = None) -> int:
    """value as an int (not a bool) in [low, high].

    Raises:
        ValueError: Wrong type or out of range.
    """
    is_int = isinstance(value, int) and not isinstance(value, bool)
    if not is_int or value < low or (high is not None and value > high):
        raise ValueError(f"{name} must be an int in [{low}, {high}], got {value!r}")
    return value


def require_bool(name: str, value: object) -> None:
    """Raise ValueError unless value is a real bool (a truthy string must not pass)."""
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a bool, got {value!r}")


def check_intent(intent: OrderIntent) -> None:
    """Validate an OrderIntent; see its Raises section."""
    if intent.asset_class not in ASSET_CLASSES or intent.side not in SIDES:
        raise ValueError(f"bad asset_class/side: {intent.asset_class!r}/{intent.side!r}")
    if not intent.book.strip() or not intent.symbol.strip():
        raise ValueError(f"book and symbol must not be blank: {intent.book!r}/{intent.symbol!r}")
    require_bool("is_opening", intent.is_opening)
    require_bool("is_leveraged_etf", intent.is_leveraged_etf)
    require_decimal("est_cost", intent.est_cost, is_non_negative=True)
    require_decimal("position_value", intent.position_value, is_non_negative=True)
    _check_size(intent)
    _check_side(intent)
    _check_estimates(intent)


def _check_size(intent: OrderIntent) -> None:
    """Exactly one positive size; whole qty for options and shorts; notional cost honest."""
    if (intent.qty is None) == (intent.notional is None):
        raise ValueError("set exactly one of qty and notional")
    size = require_decimal("qty/notional", intent.size)
    if size <= 0:
        raise ValueError(f"order size must be above 0, got {size}")
    # Alpaca takes whole contracts only and doesn't short fractional shares.
    needs_whole = intent.asset_class == "option" or intent.side == "short"
    is_whole = intent.qty is not None and intent.qty == intent.qty.to_integral_value()
    if needs_whole and not is_whole:
        raise ValueError("options and shorts need a whole-number qty")
    # A notional order spends at least its notional: a lower est_cost would understate it.
    if intent.notional is not None and intent.est_cost < intent.notional:
        raise ValueError(f"est_cost {intent.est_cost} is below notional {intent.notional}")


def _check_side(intent: OrderIntent) -> None:
    """Free entries and sides that contradict is_opening fail."""
    if intent.is_opening and intent.est_cost == 0:
        # A free entry would slip past every money guard.
        raise ValueError("an opening order must have est_cost above 0")
    # Alpaca calls a sell with nothing held a short (and an option sell-to-open is
    # writing), so selling to open must say side="short" and meet the short rules.
    if intent.side == "sell" and intent.is_opening:
        raise ValueError('an opening sell must use side="short"')
    if intent.side == "short" and not intent.is_opening:
        raise ValueError('side="short" always opens; cover a short with side="buy"')


def require_estimate(name: str, value: object, low: float, high: float) -> None:
    """Raise ValueError unless value is None or a finite int/float (not a bool) in [low, high].

    The threshold gate compares these, so True (== 1) or inf must not slip through.
    """
    if value is None:
        return
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    if not is_number or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be a finite number in [{low}, {high}], got {value!r}")


def _check_estimates(intent: OrderIntent) -> None:
    """The decider's EV (any finite %) and probability (0-1), when given."""
    require_estimate("ev_pct", intent.ev_pct, -math.inf, math.inf)
    require_estimate("probability", intent.probability, 0.0, 1.0)


def check_state(state: BookState) -> None:
    """Validate a BookState; see its Raises section."""
    for name in POSITIVE_STATE_MONEY:
        if require_decimal(name, getattr(state, name)) <= 0:
            raise ValueError(f"{name} must be above 0, got {getattr(state, name)}")
    require_decimal("realized_pnl", state.realized_pnl)
    for name in NON_NEGATIVE_STATE_MONEY:
        require_decimal(name, getattr(state, name), is_non_negative=True)
    require_int("options_trading_level", state.options_trading_level, 0, MAX_OPTIONS_LEVEL)
    require_int("orders_last_hour", state.orders_last_hour, 0)
    require_bool("has_margin_deficit", state.has_margin_deficit)
    require_bool("halted", state.halted)
