"""snapshot: read a book's Alpaca account, positions and open orders into the guards' BookState.

Account fields come from Alpaca; what the account can't know (pot, set-aside, realized P&L,
day-open and peak equity, pending entry cost, orders in the last hour, the halted flag)
comes from the desk DB through a BookLedger the caller builds. Nothing is defaulted to a
permissive value. The removed PDT fields (pattern_day_trader, daytrade_count,
daytrading_buying_power) are never read (spikes.md section 1).

Core + satellite: by default the state is the book's active sleeve, the part the agents
trade. Its open cost holds the core's reserve (per core symbol the larger of its target
and its market value) in place of the core positions' cost basis, so the pot cap is
pot + realized - set-aside - core - the sleeve's own positions and pending entries: an
unbuilt core's money stays reserved, a built one isn't counted twice, and a core that
grew keeps its growth. Only core rebalance orders ask for the whole book.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from trading_desk.broker.fields import ZERO, decimal_field, symbol_key
from trading_desk.broker.session import BookBroker
from trading_desk.guards import BookState

OPTION_ASSET_CLASS = "us_option"


@dataclass(frozen=True)
class BookLedger:
    """A book's values from the desk DB/journal, the part of BookState Alpaca can't give.

    Attributes:
        pot, realized_pnl, set_aside: The pot rules (spec 7.2), exact USD.
        day_open_equity, peak_equity: From equity_marks; None for a book with no mark yet,
            which takes Alpaca's last_equity (yesterday's close) and the higher of that and
            current equity. Never 0: the loss limits measure against these. The snapshot's
            peak is never below current equity; when state.peak_equity is above the
            ledger's, the caller must persist it as the new peak mark.
        pending_entry_cost: est_cost of opening orders sent but not yet filled, USD: the sum of
            orders_log.est_cost for the book's opening legs whose status is not filled,
            canceled, rejected, failed or expired (record_answer stores Alpaca's own
            status, e.g. accepted or new, so those count as pending).
        orders_last_hour: Orders sent for the book in the last 60 minutes (orders_log).
        halted: The book's drawdown-halt flag.
    """

    pot: Decimal
    realized_pnl: Decimal
    set_aside: Decimal
    day_open_equity: Decimal | None
    peak_equity: Decimal | None
    pending_entry_cost: Decimal
    orders_last_hour: int
    halted: bool

    @property
    def book_value(self) -> Decimal:
        """pot + realized P&L - set-aside (spec 7.1a): what the core's weights apply to."""
        return self.pot + self.realized_pnl - self.set_aside


@dataclass(frozen=True)
class AccountSnapshot:
    """One fresh read of a book's account.

    Attributes:
        state: The guards' input for check_order.
        positions, open_orders: Alpaca's raw JSON (decimal strings intact).
        multiplier: Alpaca's buying-power multiplier (1 under $2k equity), for the decider.
        is_trading_blocked: Alpaca has blocked trading on the account.
    """

    state: BookState
    positions: tuple[dict[str, Any], ...]
    open_orders: tuple[dict[str, Any], ...]
    multiplier: Decimal
    is_trading_blocked: bool


def snapshot(
    broker: BookBroker, ledger: BookLedger, *, is_whole_book: bool = False
) -> AccountSnapshot:
    """Read account, positions and open orders (3 rate-limited calls) and build BookState.

    Args:
        broker: The book's handle.
        ledger: The book's DB-side values.
        is_whole_book: State for the whole book (core rebalance orders only); False gives
            the active sleeve the agents trade (the book's core taken out).

    Returns:
        The snapshot.

    Raises:
        BrokerApiError: A read failed after retries.
        BrokerError: The account lacks a field the guards need.
        ValueError: The combined values fail the guards' BookState checks (don't trade).
    """
    account = broker.call(broker.api.get_account)
    positions = tuple(broker.call(broker.api.get_positions))
    open_orders = tuple(broker.call(broker.api.get_open_orders))
    core = {} if is_whole_book else broker.book.core_targets(ledger.book_value)
    state = build_state(account, positions, ledger, core)
    return AccountSnapshot(
        state=state,
        positions=positions,
        open_orders=open_orders,
        multiplier=decimal_field(account, "multiplier"),
        is_trading_blocked=bool(account.get("trading_blocked") or account.get("account_blocked")),
    )


def build_state(
    account: dict[str, Any],
    positions: tuple[dict[str, Any], ...],
    ledger: BookLedger,
    core: Mapping[str, Decimal] | None = None,
) -> BookState:
    """BookState from Alpaca's account and positions plus the ledger (no network).

    Args:
        account, positions: Alpaca's JSON.
        ledger: The book's DB-side values.
        core: Core symbol -> target value (of the book value), USD, for the active
            sleeve's state (open cost
            = the core reserve + the other positions' cost basis + pending entries).
            Pending core orders stay in the ledger's pending cost (briefly counted twice
            until they fill: safe). None or empty: the whole book.
    """
    sleeve, reserve = _split_core(positions, core or {})
    equity = decimal_field(account, "equity")
    buying = _powers(account)
    # Negative buying power means the account is already in deficit: block entries, and
    # clamp to 0 so the guards still get a valid (and fully restrictive) snapshot.
    is_deficit = any(power < 0 for power in buying) or equity < decimal_field(
        account, "maintenance_margin"
    )
    buying_power, non_marginable, options_power = (max(power, ZERO) for power in buying)
    day_open, peak = _marks(account, equity, ledger)
    return BookState(
        pot=ledger.pot,
        realized_pnl=ledger.realized_pnl,
        set_aside=ledger.set_aside,
        equity=max(equity, ZERO),
        day_open_equity=day_open,
        peak_equity=peak,
        buying_power=buying_power,
        non_marginable_buying_power=non_marginable,
        options_buying_power=options_power,
        # A missing level means options aren't known to be enabled: 0 blocks them.
        options_trading_level=int(account.get("options_trading_level") or 0),
        open_cost=reserve + _cost_basis(sleeve) + ledger.pending_entry_cost,
        options_premium_held=_cost_basis(p for p in positions if _is_long_option(p)),
        margin_short_exposure=_margin_short_exposure(account, positions),
        orders_last_hour=ledger.orders_last_hour,
        has_margin_deficit=is_deficit,
        halted=ledger.halted,
    )


def _split_core(
    positions: tuple[dict[str, Any], ...], core: Mapping[str, Decimal]
) -> tuple[list[dict[str, Any]], Decimal]:
    """(the positions outside the core, the core reserve): per core symbol the larger of
    its target and the market value held, so the core is never counted below its target
    and its growth isn't handed to the agents."""
    values = {symbol_key(str(p.get("symbol", ""))): p for p in positions}
    keys = {symbol_key(symbol): target for symbol, target in core.items()}
    reserve = sum(
        (
            max(target, abs(decimal_field(values[key], "market_value")) if key in values else ZERO)
            for key, target in keys.items()
        ),
        ZERO,
    )
    sleeve = [p for p in positions if symbol_key(str(p.get("symbol", ""))) not in keys]
    return sleeve, reserve


def _marks(account: dict[str, Any], equity: Decimal, ledger: BookLedger) -> tuple[Decimal, Decimal]:
    """(day-open, peak) equity: the ledger's marks, else Alpaca's last_equity for a new book."""
    day_open = ledger.day_open_equity
    if day_open is None:
        day_open = decimal_field(account, "last_equity")
    # A new high counts at once, so drawdown is measured from it even before it's stored.
    peak = max(ledger.peak_equity or day_open, day_open, equity)
    return day_open, peak


def _powers(account: dict[str, Any]) -> tuple[Decimal, Decimal, Decimal]:
    """(buying_power, non_marginable_buying_power, options_buying_power)."""
    names = ("buying_power", "non_marginable_buying_power", "options_buying_power")
    first, second, third = (decimal_field(account, name) for name in names)
    return first, second, third


def _cost_basis(positions: Any) -> Decimal:
    """Total absolute cost basis (shorts report it negative)."""
    return sum((abs(decimal_field(p, "cost_basis")) for p in positions), ZERO)


def _is_long_option(position: dict[str, Any]) -> bool:
    """True for a bought option (premium paid and at risk)."""
    return position.get("asset_class") == OPTION_ASSET_CLASS and position.get("side") == "long"


def _margin_short_exposure(
    account: dict[str, Any], positions: tuple[dict[str, Any], ...]
) -> Decimal:
    """Short market value plus any margin loan (negative cash), USD."""
    shorts = sum(
        (abs(decimal_field(p, "market_value")) for p in positions if p.get("side") == "short"),
        ZERO,
    )
    borrowed = max(-decimal_field(account, "cash"), ZERO)
    return shorts + borrowed
