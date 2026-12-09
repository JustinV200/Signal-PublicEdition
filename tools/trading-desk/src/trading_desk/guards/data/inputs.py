"""What the order guards read: the order and a snapshot of its book (spec 7.1-7.3, 7.17).

Plain frozen data, no behaviour beyond validation. The broker client builds both just
before sending: the OrderIntent from the proposed order plus Alpaca's positions, the
BookState from the desk DB and a fresh Alpaca account read. Neither carries a limit value:
limits come only from config (see check.py). Validation lives in validation.py.
"""

from dataclasses import dataclass
from decimal import Decimal

from trading_desk.guards.data.validation import check_intent, check_state


@dataclass(frozen=True)
class OrderIntent:
    """One order on its way to Alpaca.

    Attributes:
        book: Book name (must match a [[books]] entry in config).
        symbol: Ticker, option contract or crypto pair.
        asset_class: "equity", "option" or "crypto".
        side: "buy", "sell" or "short" ("short" opens a short; cover with "buy").
        is_opening: True when the order adds exposure. The broker client derives this from
            Alpaca's positions, never from model output, since closing orders skip the
            entry rules.
        est_cost: Estimated total cost in USD, fees and slippage included (spec 7.2). The
            broker client computes it in code from a live quote x qty plus fees, never
            from model output: every money guard trusts it. At least the notional.
        position_value: Absolute market value already held in this symbol by the book
            (0 if none; Alpaca reports shorts as negative, so pass abs), so adding to a
            position counts against the max-per-position rule.
        is_leveraged_etf: The symbol is a leveraged ETF.
        qty, notional: Exactly one is set: size in shares/contracts/coins, or in dollars.
            Options and shorts need a whole-number qty.
        ev_pct, probability: The decider's expected value (%) and win probability (0-1),
            checked against the preset's decision threshold. None means not given.
        is_core: A code-made order for the book's core (config core weights, no model):
            skips the decision threshold and max per position, every other rule applies.
            Set only by the core rebalancer, never from model output.

    Raises:
        ValueError: Blank book or symbol; unknown asset class or side; ev_pct not a
            finite number or probability outside 0-1 (bools refused); money or size not
            a Decimal; both or neither of qty/notional; a non-positive size; a fractional
            or notional option or short; est_cost below the notional; a negative cost or
            position value; a zero-cost opening order; or a side that contradicts
            is_opening. Caller bugs.
    """

    book: str
    symbol: str
    asset_class: str
    side: str
    is_opening: bool
    est_cost: Decimal
    position_value: Decimal
    is_leveraged_etf: bool
    qty: Decimal | None = None
    notional: Decimal | None = None
    ev_pct: float | None = None
    probability: float | None = None
    is_core: bool = False

    def __post_init__(self) -> None:
        """Reject malformed intents early (a bug in the caller, not a trading decision)."""
        check_intent(self)

    @property
    def size(self) -> Decimal:
        """The order's size in its own unit: qty when set, else notional."""
        return self.qty if self.qty is not None else self.notional  # type: ignore[return-value]


@dataclass(frozen=True)
class BookState:
    """One book and its Alpaca account, read just before the order. Every field is
    required: a forgotten safety input must fail loudly, not default to "all clear".

    Never holds the removed PDT fields (pattern_day_trader, daytrade_count,
    daytrading_buying_power; spikes.md section 1).

    Attributes:
        pot, realized_pnl, set_aside: The book's pot rules (spec 7.2). The owner can change
            the set-aside at runtime, so these come from the desk DB, not config.
        equity, day_open_equity, peak_equity: Current, start-of-day and high-water equity.
        buying_power, non_marginable_buying_power, options_buying_power: Live account fields.
        options_trading_level: The account's effective options level (0-3).
        open_cost: Cost basis of the book's open positions plus its pending opening orders,
            USD; money already deployed comes off the pot cap.
        options_premium_held, margin_short_exposure: Current exposure in USD.
        orders_last_hour: Orders sent for this book in the past 60 minutes.
        has_margin_deficit: Alpaca reports an intraday margin deficit or margin call.
        halted: The book is stopped (drawdown halt) until the owner resumes it.

    Raises:
        ValueError: A money field that isn't a finite Decimal; pot, day-open equity or
            peak equity <= 0; a negative set-aside, equity, buying power, open cost,
            exposure or order count; or an options level outside 0-3. realized_pnl may be
            negative.
    """

    pot: Decimal
    realized_pnl: Decimal
    set_aside: Decimal
    equity: Decimal
    day_open_equity: Decimal
    peak_equity: Decimal
    buying_power: Decimal
    non_marginable_buying_power: Decimal
    options_buying_power: Decimal
    options_trading_level: int
    open_cost: Decimal
    options_premium_held: Decimal
    margin_short_exposure: Decimal
    orders_last_hour: int
    has_margin_deficit: bool
    halted: bool

    def __post_init__(self) -> None:
        """Reject a snapshot that could loosen a cap (negative open cost, float money...)."""
        check_state(self)
