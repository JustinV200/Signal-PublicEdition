"""build_state: Alpaca account fields plus the DB ledger into the guards' BookState."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from trading_desk.broker import BrokerError
from trading_desk.broker.snapshot import build_state
from trading_desk.guards import pot_cap

ACCOUNT = {
    "equity": "1000", "last_equity": "900", "cash": "1000", "buying_power": "2000",
    "non_marginable_buying_power": "1000", "options_buying_power": "1000",
    "options_trading_level": 2, "maintenance_margin": "0", "multiplier": "2",
}  # fmt: skip


# (account changes, ledger changes, expected BookState fields)
STATE_CASES = [
    ({"buying_power": "-5"}, {}, {"buying_power": D(0), "has_margin_deficit": True}),
    ({"maintenance_margin": "1001"}, {}, {"has_margin_deficit": True}),
    ({}, {}, {"day_open_equity": D(900), "peak_equity": D(1000), "has_margin_deficit": False}),
    ({}, {"day_open_equity": D(950), "peak_equity": D(980)}, {"peak_equity": D(1000)}),
]


@pytest.mark.parametrize(("account_changes", "ledger_changes", "expected"), STATE_CASES)
def test_build_state(ledger, account_changes, ledger_changes, expected):
    state = build_state(ACCOUNT | account_changes, (), replace(ledger, **ledger_changes))
    assert {name: getattr(state, name) for name in expected} == expected


@pytest.mark.parametrize(
    ("core", "open_cost"),
    [
        (None, D(5000)),  # whole book: every position's cost basis
        # Active sleeve: VTI reserved at its $4500 market value (above its $4000 target),
        # unbuilt BND at its $3000 target, plus XYZ's $1000: VTI's cost isn't counted twice.
        ({"VTI": D(4000), "BND": D(3000)}, D(8500)),
    ],
)
def test_active_sleeve_reserves_the_core(ledger, make_position, core, open_cost):
    vti = make_position("VTI", "40", "100") | {"market_value": "4500"}
    positions = (vti, make_position("XYZ", "100", "10"))
    state = build_state(ACCOUNT | {"buying_power": "20000"}, positions, ledger, core)
    assert state.open_cost == open_cost
    assert pot_cap(state) == ledger.pot - open_cost


def test_missing_account_field_fails_closed(ledger):
    account = {key: value for key, value in ACCOUNT.items() if key != "buying_power"}
    with pytest.raises(BrokerError):
        build_state(account, (), ledger)
