"""ContextPack: everything the decider and day reviewer see about one book (spec 7.6, 7.9).

Plain frozen data the daemon fills before each decision. It has its own types, so the
watcher, broker and store packages stay independent of the prompts: the daemon maps their
values in. Today's pre-market research brief rides in `research` and company earnings
facts in `earnings`; the knowledge-graph items join in M2. It has no
field for keys or any other secret, so none can reach a prompt through it.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from trading_desk.agents.context.earnings import EarningsLine
from trading_desk.agents.context.facts import NewsFacts, PriceSummary
from trading_desk.agents.context.research import ResearchBrief

TRIGGER_ESCALATION = "escalation"
TRIGGER_PREMARKET = "premarket"
TRIGGER_EOD = "eod"
TRIGGER_INTERRUPT = "interrupt"
TRIGGERS = (TRIGGER_ESCALATION, TRIGGER_PREMARKET, TRIGGER_EOD, TRIGGER_INTERRUPT)


@dataclass(frozen=True)
class BookNumbers:
    """The book's money, from BookState and the pot rules (USD, exact).

    Attributes:
        cash, equity: From the Alpaca account.
        buying_power_left: What code will still let the book spend (pot cap and Alpaca).
        pot_cap: pot + realized P&L - set-aside (spec 7.2).
        set_aside: Money the owner took out of play.
    """

    cash: Decimal
    equity: Decimal
    buying_power_left: Decimal
    pot_cap: Decimal
    set_aside: Decimal


@dataclass(frozen=True)
class PositionLine:
    """One Alpaca position: signed qty (negative = short), average entry, market value."""

    symbol: str
    qty: Decimal
    avg_entry: Decimal
    market_value: Decimal


@dataclass(frozen=True)
class CoreLine:
    """One core holding (config symbol, code-managed): its target and what's held now."""

    symbol: str
    target_pct: float
    target_value: Decimal
    market_value: Decimal


@dataclass(frozen=True)
class OpenTradeLine:
    """One open desk trade and its stored thesis (None fields for adopted trades).

    `opened` is when it was opened (ISO, market time; None if unknown), so a position
    carried from an earlier day can't read as one of today's trades.
    """

    trade_id: int
    symbol: str
    side: str
    qty: str
    opened: str | None = None
    stop: Decimal | None = None
    target: Decimal | None = None
    usage_out: str | None = None
    rationale: str | None = None


@dataclass(frozen=True)
class DayTradeLine:
    """One desk trade opened or closed on the pack's market day (spec 7.12 summary input).

    Attributes:
        trade_id, symbol, side, qty: The trades row (side is the opening side).
        opened, closed: ISO times in market time (closed None = still open).
        entry, exit: Average fill prices (None until filled / exited).
        pnl: Realized P&L in USD after fees (None until it has exited).
    """

    trade_id: int
    symbol: str
    side: str
    qty: str
    opened: str | None
    closed: str | None
    entry: Decimal | None
    exit: Decimal | None
    pnl: Decimal | None


@dataclass(frozen=True)
class WatchEntry:
    """One ranked watchlist symbol: its signal score and last price, if known."""

    symbol: str
    score: float
    last_price: Decimal | None = None


@dataclass(frozen=True)
class FlagLine:
    """One watcher flag. `symbol` and `headline` may come from news, so both are untrusted.

    Attributes:
        symbol: The symbol it's about.
        kind: The flag kind (big_move, news_hit, near_stop, ...).
        detail: The watcher's one-line description.
        priority: Higher matters more.
        headline: The news headline behind it, if any.
        news: For a news flag, its code-computed timing and moves.
    """

    symbol: str
    kind: str
    detail: str
    priority: int
    headline: str | None = None
    news: NewsFacts | None = None


@dataclass(frozen=True)
class IdleCash:
    """The active sleeve has sat mostly in cash (premarket nudge; code-computed).

    Attributes:
        cash: Sleeve value not in sleeve positions, USD.
        invested_pct: Sleeve positions' market value as % of the sleeve value.
        trading_days: Trading days in a row it has been idle, before today.
    """

    cash: Decimal
    invested_pct: float
    trading_days: int


@dataclass(frozen=True)
class ContextPack:
    """One decision's input.

    Attributes:
        book, preset, mode: The book's name, preset and "paper"/"live".
        numbers: Its money.
        positions, open_trades: What it holds, and the desk's trades with theses.
        watchlist: Ranked watchlist, best first.
        flags: Flags that led to this call.
        stale_sources: Data sources that are down or behind.
        trigger: One of TRIGGERS.
        now: When the pack was built (timezone-aware).
        prices: Each flagged symbol's day so far (code-computed).
        todays_trades: Trades opened or closed on now's market day; the only trades the
            EOD summary may call today's.
        research: Today's pre-market research brief, if any (model-written, untrusted).
        core: The book's core holdings, managed by code and not tradable by agents (their
            positions and trades are left out of positions/open_trades).
        earnings: Earnings facts (Finnhub, third-party) for the held, watched and flagged
            stocks that have any.
        idle_cash: Set on a premarket pack when the active sleeve has been mostly cash for
            days, so the decider answers it (starter positions or a reason to wait).

    Raises:
        ValueError: Unknown trigger.
    """

    book: str
    preset: str
    mode: str
    numbers: BookNumbers
    positions: tuple[PositionLine, ...]
    open_trades: tuple[OpenTradeLine, ...]
    watchlist: tuple[WatchEntry, ...]
    flags: tuple[FlagLine, ...]
    stale_sources: tuple[str, ...]
    trigger: str
    now: datetime
    prices: tuple[PriceSummary, ...] = ()
    todays_trades: tuple[DayTradeLine, ...] = ()
    research: ResearchBrief | None = None
    core: tuple[CoreLine, ...] = ()
    earnings: tuple[EarningsLine, ...] = ()
    idle_cash: IdleCash | None = None

    def __post_init__(self) -> None:
        """Refuse a trigger the prompts don't know."""
        if self.trigger not in TRIGGERS:
            raise ValueError(f"unknown trigger {self.trigger!r}; expected one of {TRIGGERS}")
