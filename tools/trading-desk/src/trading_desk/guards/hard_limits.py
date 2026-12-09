"""Hard risk limits (spec 7.17). Values come only from the config RiskLimits passed in.

A trip blocks new entries only: check.py lets closing orders through and nothing here
sells anything. Exposure trips are checked last, on an order that passed everything
else. Every trip is returned as a LimitTrip with the book and current numbers so the
caller can text the owner. Loss limits trip on reaching the limit; exposure limits allow
an order that lands exactly on the limit.
"""

from decimal import Decimal

from trading_desk.config import RiskLimits
from trading_desk.guards.data import BookState, LimitTrip, OrderIntent
from trading_desk.guards.margin_guard import margin_used
from trading_desk.guards.money import percent_of

DAILY_LOSS = "daily_loss"
DRAWDOWN = "drawdown_halt"
OPTIONS_PREMIUM = "options_premium"
MARGIN_SHORT = "margin_short_exposure"
ORDERS_PER_HOUR = "orders_per_hour"


def _loss_trip(
    name: str, book: str, base: Decimal, equity: Decimal, percent: float
) -> LimitTrip | None:
    """A trip when equity has fallen percent or more below base (day open or peak)."""
    loss = base - equity
    threshold = percent_of(base, percent)
    if loss <= 0 or loss < threshold:
        return None
    message = f"{book}: {name} down ${loss} from ${base} (limit {percent}% = ${threshold})"
    return LimitTrip(name, book, loss, threshold, message)


def _exposure_trip(name: str, book: str, total: Decimal, threshold: Decimal) -> LimitTrip | None:
    """A trip when the exposure after the order would pass the threshold."""
    if total <= threshold:
        return None
    message = f"{book}: {name} would be ${total}, over the ${threshold} limit"
    return LimitTrip(name, book, total, threshold, message)


def _state_trips(book: str, state: BookState, limits: RiskLimits) -> list[LimitTrip | None]:
    """Trips that depend only on the book: daily loss, drawdown, orders per hour."""
    orders, max_orders = state.orders_last_hour, limits.max_orders_per_hour
    orders_trip = None
    if orders >= max_orders:
        message = f"{book}: {orders} orders in the last hour (limit {max_orders})"
        orders_trip = LimitTrip(
            ORDERS_PER_HOUR, book, Decimal(orders), Decimal(max_orders), message
        )
    return [
        _loss_trip(DAILY_LOSS, book, state.day_open_equity, state.equity, limits.daily_loss_pct),
        _loss_trip(DRAWDOWN, book, state.peak_equity, state.equity, limits.drawdown_halt_pct),
        orders_trip,
    ]


def _exposure_trips(
    intent: OrderIntent, state: BookState, limits: RiskLimits
) -> list[LimitTrip | None]:
    """Trips this opening order would cause: options premium and margin/short exposure."""
    trips: list[LimitTrip | None] = []
    if intent.asset_class == "option":
        total = state.options_premium_held + intent.est_cost
        ceiling = percent_of(state.equity, limits.max_options_premium_pct)
        trips.append(_exposure_trip(OPTIONS_PREMIUM, intent.book, total, ceiling))
    added = margin_used(intent, state)
    if added > 0:
        total = state.margin_short_exposure + added
        ceiling = percent_of(state.equity, limits.max_margin_short_pct)
        trips.append(_exposure_trip(MARGIN_SHORT, intent.book, total, ceiling))
    return trips


def state_trips(book: str, state: BookState, limits: RiskLimits) -> tuple[LimitTrip, ...]:
    """Hard limits tripped by the book itself, whatever the order: daily loss, drawdown,
    orders per hour.

    Args:
        book: Book name, for the trip records.
        state: The book snapshot.
        limits: The book's hard limits from config.

    Returns:
        The trips, in a stable order; empty when none tripped.
    """
    return tuple(trip for trip in _state_trips(book, state, limits) if trip is not None)


def exposure_trips(
    intent: OrderIntent, state: BookState, limits: RiskLimits
) -> tuple[LimitTrip, ...]:
    """Hard limits this opening order would trip: options premium, margin/short exposure.

    Call only for an order that passed every other entry rule, at the size it would be
    sent, so a proposal rejected anyway doesn't text the owner about a limit.

    Args:
        intent: The opening order as it would be sent.
        state: The book snapshot.
        limits: The book's hard limits from config.

    Returns:
        The trips; empty when none tripped.
    """
    return tuple(trip for trip in _exposure_trips(intent, state, limits) if trip is not None)
