"""Hard-limit boundary table (spec 7.17 acceptance), plus the fail-closed cases of check_order."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from trading_desk.guards import (
    ALLOW,
    DAILY_LOSS,
    DRAWDOWN,
    MARGIN_SHORT,
    OPTIONS_PREMIUM,
    ORDERS_PER_HOUR,
    REJECT,
)

CLOSE = {"side": "sell", "is_opening": False}
OPTION = {"asset_class": "option"}
SHORT = {"side": "short"}
DAY_DOWN = {"day_open_equity": D(4000), "peak_equity": D(4000)}
PEAK_8K = {"day_open_equity": D(4000), "peak_equity": D(8000)}

# Aggressive book at $4,000 equity: daily loss 15% = $600, drawdown 50% of peak, options
# premium 25% = $1,000, margin/short 50% = $2,000, 30 orders an hour.
# (state changes, intent changes, tripped limit, action, halt)
LIMIT_CASES = [
    ({**DAY_DOWN, "equity": D(3401)}, {}, None, ALLOW, False),
    ({**DAY_DOWN, "equity": D(3400)}, {}, DAILY_LOSS, REJECT, False),
    ({**PEAK_8K, "equity": D(4001), "day_open_equity": D(4001)}, {}, None, ALLOW, False),
    ({**PEAK_8K, "equity": D(4000)}, {}, DRAWDOWN, REJECT, True),
    ({"options_premium_held": D(900)}, {**OPTION, "est_cost": D(100)}, None, ALLOW, False),
    (
        {"options_premium_held": D(900)},
        {**OPTION, "est_cost": D("100.01")},
        OPTIONS_PREMIUM,
        REJECT,
        False,
    ),
    ({"margin_short_exposure": D(1900)}, {**SHORT, "est_cost": D(100)}, None, ALLOW, False),
    (
        {"margin_short_exposure": D(1900)},
        {**SHORT, "est_cost": D("100.01")},
        MARGIN_SHORT,
        REJECT,
        False,
    ),
    ({"orders_last_hour": 29}, {}, None, ALLOW, False),
    ({"orders_last_hour": 30}, {}, ORDERS_PER_HOUR, REJECT, False),
    # A trip blocks entries only: exits still go out, and the trip is still reported.
    ({**DAY_DOWN, "equity": D(3000)}, CLOSE, DAILY_LOSS, ALLOW, False),
    ({**PEAK_8K, "equity": D(4000)}, CLOSE, DRAWDOWN, ALLOW, True),
    ({"orders_last_hour": 99}, CLOSE, ORDERS_PER_HOUR, ALLOW, False),
    ({"halted": True}, CLOSE, None, ALLOW, False),
    ({"halted": True}, {}, None, REJECT, False),
    # A proposal rejected by another rule reports no exposure trip (no needless text).
    (
        {"options_trading_level": 1, "options_premium_held": D(900)},
        {**OPTION, "est_cost": D("100.01")},
        None,
        REJECT,
        False,
    ),
    ({"equity": D("1999.99")}, {**SHORT, "est_cost": D(1000)}, None, REJECT, False),
]


@pytest.mark.parametrize(
    ("state_changes", "intent_changes", "tripped", "action", "halt"), LIMIT_CASES
)
def test_hard_limit_boundaries(decide, state_changes, intent_changes, tripped, action, halt):
    decision = decide("aggressive", state_changes, intent_changes)
    assert decision.action == action
    assert [trip.limit for trip in decision.trips] == ([tripped] if tripped else [])
    assert all(
        trip.book == "aggressive" and trip.current >= trip.threshold for trip in decision.trips
    )
    assert decision.halt_book is halt


@pytest.mark.parametrize("fault", ["unknown_book", "pdt_mode"])
def test_unknown_book_or_pdt_mode_fails_closed(decide, settings, fault):
    book = "nope" if fault == "unknown_book" else "aggressive"
    if fault == "pdt_mode":
        settings = replace(settings, pdt=replace(settings.pdt, mode="legacy_count"))
    decision = decide(book, {}, {}, settings)
    assert decision.action == REJECT
    assert [reason.rule for reason in decision.reasons] == [fault]


# Inputs that would slip past the guards are refused when built: (state, intent changes).
MALFORMED_INPUTS = [
    ({}, {"side": "sell"}),  # selling to open is a short: must say side="short"
    ({}, {"side": "short", "is_opening": False}),  # a short never closes anything
    ({}, {"est_cost": D(0)}),  # a free entry would pass every money guard
    ({}, {"est_cost": 10.5}),  # float money
    ({}, {"qty": True}),  # a bool is not a size
    ({}, {"qty": None, "notional": D(5000), "est_cost": D(1)}),  # understated notional cost
    ({}, {"asset_class": "option", "qty": D("1.5")}),  # whole contracts only
    ({}, {"side": "short", "qty": D("0.5")}),  # no fractional shorts
    ({}, {"asset_class": "option", "qty": None, "notional": D(10)}),
    ({}, {"ev_pct": True}),  # threshold estimates: no bools, inf or p > 1
    ({}, {"probability": 1.5}),
    ({}, {"ev_pct": float("inf")}),
    ({}, {"symbol": ""}),
    ({"open_cost": D(-1000)}, {}),  # would raise the pot cap
    ({"set_aside": D(-1)}, {}),
    ({"options_premium_held": D(-1)}, {}),
    ({"margin_short_exposure": D(-1)}, {}),
    ({"orders_last_hour": -1}, {}),
    ({"buying_power": 1e9}, {}),  # float money
    ({"equity": D(-1)}, {}),
    ({"pot": D(0)}, {}),
    ({"day_open_equity": D(0)}, {}),  # would disable the daily-loss limit
    ({"peak_equity": D(0)}, {}),  # would disable the drawdown halt
    ({"options_trading_level": 4}, {}),
]


@pytest.mark.parametrize(("state_changes", "intent_changes"), MALFORMED_INPUTS)
def test_malformed_input_is_refused(decide, state_changes, intent_changes):
    with pytest.raises(ValueError):
        decide("aggressive", state_changes, intent_changes)
