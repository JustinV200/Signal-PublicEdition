"""plan_core: the orders that bring a book's core back to its targets (pure, no I/O).

Each core holding's value (Alpaca's market value) is compared with its target (book value
x weight; book value = pot + realized P&L - set-aside, spec 7.1a). Off by more than the
drift band (DRIFT_BAND_PP percentage points of the book value, at
most half the target so a small weight still gets built, at least MIN_TRADE_USD) it is
topped up with a notional market buy (fractional; no bracket, since Alpaca refuses
fractional brackets, and no stop) or trimmed with a close-only market sell. An empty core
holding is far below target, so the first run builds the core.
"""

from collections.abc import Mapping
from datetime import date
from decimal import ROUND_DOWN, Decimal

from trading_desk.broker import (
    AccountSnapshot,
    Proposal,
    decimal_field,
    notional_cost,
    signed_qty,
    symbol_key,
)
from trading_desk.guards import pot_cap

# Drift band: a holding within this many percentage points of the book value of its
# target is left alone (VTI at 40% of the book trades below 35% or above 45%).
DRIFT_BAND_PP = Decimal(5)
# Alpaca's smallest notional order, and the smallest drift worth trading.
MIN_TRADE_USD = Decimal(1)
CENTS = Decimal("0.01")
# Alpaca takes fractional share quantities to 9 decimal places.
QTY_STEP = Decimal("0.000000001")
ONE_HUNDRED = Decimal(100)
HALF = Decimal("0.5")


def drift_band(target: Decimal, book_value: Decimal) -> Decimal:
    """How far a holding may sit from its target, USD, before it's traded: DRIFT_BAND_PP
    points of the book value, but never more than half the target (a 3% weight must still
    get built) and never under MIN_TRADE_USD."""
    return max(min(book_value * DRIFT_BAND_PP / ONE_HUNDRED, target * HALF), MIN_TRADE_USD)


def plan_core(
    targets: Mapping[str, Decimal], account: AccountSnapshot, day: date
) -> tuple[Proposal, ...]:
    """Trims first, then buys, in config order.

    Args:
        targets: Core symbol -> target value, USD (Book.core_targets of the book value).
        account: One whole-book snapshot (is_whole_book=True). Buys may spend at most the
            pot cap and the account's cash (the core never buys on margin); each buy's
            cost with the broker's fee buffer comes off that room, and a buy is cut to
            what's left.
        day: The ET trading day, in each proposal_id, so a retry the same day resumes
            the order already sent instead of sending a second one.

    Returns:
        Core proposals (is_core set). A symbol with an open order is skipped (still in
        flight); a short position in a core symbol is left alone.

    Raises:
        BrokerError: A position lacks market_value or qty.
    """
    state = account.state
    room = min(pot_cap(state), state.non_marginable_buying_power)
    book_value = state.pot + state.realized_pnl - state.set_aside
    held = {symbol_key(str(p.get("symbol", ""))): p for p in account.positions}
    busy = {symbol_key(str(o.get("symbol", ""))) for o in account.open_orders}
    trims, buys = [], []
    for symbol, target in targets.items():
        key = symbol_key(symbol)
        position = held.get(key)
        qty = signed_qty(position) if position else Decimal(0)
        if key in busy or qty < 0:
            continue
        value = decimal_field(position, "market_value") if position else Decimal(0)
        band = drift_band(target, book_value)
        if value - target > band and qty > 0:
            # Sell the excess's worth at the position's own price (market value / qty).
            trim = ((value - target) * qty / value).quantize(QTY_STEP, ROUND_DOWN)
            if trim > 0:
                trims.append(_proposal(day, symbol, "sell", qty=trim))
        elif target - value > band:
            notional = _affordable(target - value, room)
            if notional >= MIN_TRADE_USD:
                buys.append(_proposal(day, symbol, "buy", notional=notional))
                room -= notional_cost(notional)
    return tuple(trims + buys)


def _affordable(shortfall: Decimal, room: Decimal) -> Decimal:
    """The shortfall, cut so its cost with the fee buffer fits room, in whole cents."""
    most = room / notional_cost(Decimal(1)) if room > 0 else Decimal(0)
    return min(shortfall, most).quantize(CENTS, ROUND_DOWN)


def _proposal(
    day: date,
    symbol: str,
    side: str,
    *,
    qty: Decimal | None = None,
    notional: Decimal | None = None,
) -> Proposal:
    """A core market order: no stop or target (the core is held, not traded), close-only
    for a trim so it can never open a short."""
    return Proposal(
        proposal_id=f"core-{day.isoformat()}-{symbol}-{side}",
        symbol=symbol,
        asset_class="equity",
        side=side,
        # The core has no exits: Proposal's stop/target are only read for a bracket, and a
        # notional buy or a close is never one (books/exits.py does the same).
        stop=None,  # type: ignore[arg-type]
        target=None,  # type: ignore[arg-type]
        qty=qty,
        notional=notional,
        close_only=side == "sell",
        is_core=True,
    )
