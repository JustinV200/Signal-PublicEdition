"""Lot matching for settle_trades: replay entry and exit fills into per-trade realized P&L.

Pure (no DB). Each filled entry is a lot; each exit fill takes quantity off the lots of
its symbol, its own trade's lot first when the exit is known to belong to one (a bracket
leg), then oldest first (FIFO). Realized P&L accumulates per lot as exits land, so a
partial close carries the realized part while the rest stays open.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from trading_desk.broker import symbol_key

ZERO = Decimal(0)


@dataclass
class Lot:
    """One trade's filled position and what has been exited from it.

    Attributes:
        trade_id: The trades row.
        direction: 1 for a long (bought), -1 for a short (sold).
        multiplier: Dollars per unit of price per unit of qty (100 for options).
        price: Average entry price; None when unknown (an adopted row without one).
        qty: Filled entry quantity.
        left: Quantity not exited yet.
        exited, exit_value: Quantity exited and its sum of qty x exit price.
        realized: Realized P&L in exact dollars (not rounded).
        last_exit_at: Time of the latest exit fill that took from this lot.
    """

    trade_id: int
    direction: int
    multiplier: Decimal
    price: Decimal | None
    qty: Decimal
    left: Decimal = field(init=False)
    exited: Decimal = ZERO
    exit_value: Decimal = ZERO
    realized: Decimal = ZERO
    last_exit_at: str | None = None

    def __post_init__(self) -> None:
        self.left = self.qty

    def take(self, qty: Decimal, price: Decimal, at: str) -> Decimal:
        """Exit up to qty at price; returns how much was taken."""
        taken = min(qty, self.left)
        self.left -= taken
        self.exited += taken
        self.exit_value += taken * price
        if self.price is not None:
            self.realized += (price - self.price) * taken * self.direction * self.multiplier
        self.last_exit_at = at
        return taken


@dataclass(frozen=True)
class Fill:
    """One entry or exit fill to replay.

    Attributes:
        at: ISO time of the fill (orders events by it).
        symbol: The traded symbol (crypto spelling may vary; compared via symbol_key).
        qty: Filled quantity (positive).
        price: Average fill price (exits need one; ignored for an entry, the lot has it).
        entry: The lot this fill opens, for an entry; None for an exit.
        own_trade_id: For an exit known to close one trade (a bracket leg), its trade id.
    """

    at: str
    symbol: str
    qty: Decimal
    price: Decimal | None = None
    entry: Lot | None = None
    own_trade_id: int | None = None


def replay(fills: list[Fill]) -> None:
    """Apply the fills in time order (entries before exits at the same time), updating
    each entry's Lot in place. Exit quantity beyond every open lot (an exit of a
    position the desk has no lot for) is dropped."""
    # shortcut: ISO strings compare in time order when they share a format (Alpaca's
    # do); a mixed-offset feed would need parsing first.
    open_lots: dict[str, list[Lot]] = {}
    for fill in sorted(fills, key=lambda f: (f.at, f.entry is None)):
        lots = open_lots.setdefault(symbol_key(fill.symbol), [])
        if fill.entry is not None:
            lots.append(fill.entry)
        elif fill.price is not None:
            _exit(lots, fill)


def _exit(lots: list[Lot], fill: Fill) -> None:
    """Take an exit fill off the symbol's lots: its own trade's first, then FIFO."""
    ordered = sorted(lots, key=lambda lot: lot.trade_id != fill.own_trade_id)
    remaining = fill.qty
    for lot in ordered:
        if remaining <= ZERO:
            break
        if lot.left > ZERO:
            remaining -= lot.take(remaining, fill.price, fill.at)  # type: ignore[arg-type]
