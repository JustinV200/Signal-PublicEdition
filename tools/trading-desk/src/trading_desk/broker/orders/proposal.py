"""Proposal: one trade the decider wants, as the broker receives it (spec 7.6).

The decider says which way (buy or sell) and how much; it never says whether the order
opens or closes (the broker derives that from Alpaca's positions, legs.py) or what it
costs (the broker prices it from a live quote, pricing.py).
"""

from dataclasses import dataclass
from decimal import Decimal

PROPOSAL_SIDES = ("buy", "sell")
ORDER_TYPES = ("market", "limit")
ASSET_CLASSES = ("equity", "option", "crypto")


def _is_positive_decimal(value: object) -> bool:
    """True for a finite Decimal above zero (floats and ints are refused)."""
    return isinstance(value, Decimal) and value.is_finite() and value > 0


@dataclass(frozen=True)
class Proposal:
    """A proposed order with its thesis stop and target.

    Attributes:
        proposal_id: Id of this decision, unique per decision for the book's lifetime (e.g.
            the decider run's id + trade index). A retry of the same decision must keep it
            (the client_order_id is derived from it and a retry resumes its legs); a new
            decision must never reuse one, or place() resumes the old one and sends nothing.
        symbol: Ticker, OCC option symbol or crypto pair (e.g. "BTC/USD").
        asset_class: "equity", "option" or "crypto".
        side: "buy" or "sell".
        stop, target: The thesis exit prices.
        is_leveraged_etf: The symbol is a leveraged ETF.
        qty, notional: Exactly one: size in shares/contracts/coins, or USD (opening buys only).
        order_type: "market" or "limit"; limit needs limit_price.
        limit_price: The limit, when order_type is "limit".
        extended_hours: Send outside regular hours (equity limit orders only; no bracket).
        ev_pct, probability: The decider's EV (%) and win probability, for the threshold.
        close_only: Only ever close what's held: any size beyond the held quantity is
            dropped instead of opening a position, and nothing is sent when nothing is
            held (usage-out closes set it, spec 7.11). Needs a qty.
        is_core: A core rebalance order made by code (never by a model): guarded against
            the whole book instead of the active sleeve, with no threshold or position
            clip (guards' OrderIntent.is_core). It has no stop or target.

    Raises:
        ValueError: Empty id or symbol, unknown side or order type, a limit order with no
            price, an unknown asset class, not exactly one size (qty or notional), or a size,
            limit_price, stop or target that isn't a positive finite Decimal, or a
            close-only notional order.
    """

    proposal_id: str
    symbol: str
    asset_class: str
    side: str
    stop: Decimal
    target: Decimal
    is_leveraged_etf: bool = False
    qty: Decimal | None = None
    notional: Decimal | None = None
    order_type: str = "market"
    limit_price: Decimal | None = None
    extended_hours: bool = False
    ev_pct: float | None = None
    probability: float | None = None
    close_only: bool = False
    is_core: bool = False

    def __post_init__(self) -> None:
        """Refuse a malformed proposal before anything is read or sent."""
        if not self.proposal_id.strip() or not self.symbol.strip():
            raise ValueError("proposal_id and symbol must not be empty")
        if self.side not in PROPOSAL_SIDES or self.order_type not in ORDER_TYPES:
            raise ValueError(f"bad side/order_type: {self.side!r}/{self.order_type!r}")
        if (self.order_type == "limit") != (self.limit_price is not None):
            raise ValueError("limit_price is required for, and only for, limit orders")
        if (self.qty is None) == (self.notional is None):
            raise ValueError("set exactly one of qty and notional")
        if self.close_only and self.notional is not None:
            # A dollar amount can't be capped at a held quantity.
            raise ValueError("a close-only order needs a qty")
        if self.asset_class not in ASSET_CLASSES:
            raise ValueError(f"unknown asset_class: {self.asset_class!r}")
        size = self.qty if self.qty is not None else self.notional
        for name, value in (
            ("size", size),
            ("limit_price", self.limit_price),
            ("stop", self.stop),
            ("target", self.target),
        ):
            # limit_price/stop/target are optional-or-required elsewhere; None is skipped.
            if value is not None and not _is_positive_decimal(value):
                raise ValueError(f"{name} must be a positive finite Decimal, got {value!r}")
