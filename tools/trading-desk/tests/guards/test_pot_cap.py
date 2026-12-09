"""Pot cap boundary table (spec 7.2 acceptance)."""

from decimal import Decimal as D

import pytest

from trading_desk.guards import ALLOW, REJECT

# (state changes, order cost, action). Aggressive book: no position cap or threshold in the way.
POT_CAP_CASES = [
    ({"pot": D(100)}, "100", ALLOW),  # exactly at the cap
    ({"pot": D(100)}, "100.01", REJECT),  # one cent over
    ({"pot": D(100), "realized_pnl": D(50), "set_aside": D(50)}, "100", ALLOW),
    ({"pot": D(100), "realized_pnl": D(50), "set_aside": D(50)}, "100.01", REJECT),  # set-aside
    ({"pot": D(100), "realized_pnl": D(-20)}, "80", ALLOW),  # a loss shrinks the cap
    ({"pot": D(100), "realized_pnl": D(-20)}, "80.01", REJECT),
    ({"pot": D(100), "buying_power": D(60)}, "60.01", REJECT),  # Alpaca's figure is lower
    ({"pot": D(100), "realized_pnl": D(-150)}, "0.01", REJECT),  # pot gone: cap is 0
    # Money already deployed comes off the cap, so a second buy can't spend the set-aside.
    ({"pot": D(100), "open_cost": D(40)}, "60", ALLOW),
    ({"pot": D(100), "open_cost": D(40)}, "60.01", REJECT),
    (
        {"pot": D(100), "realized_pnl": D(100), "set_aside": D(100), "open_cost": D(100)},
        "0.01",
        REJECT,
    ),
]


@pytest.mark.parametrize(("state_changes", "cost", "action"), POT_CAP_CASES)
def test_pot_cap_boundaries(decide, state_changes, cost, action):
    decision = decide("aggressive", state_changes, {"est_cost": D(cost)})
    assert decision.action == action
    assert ("pot_cap" in [reason.rule for reason in decision.reasons]) is (action == REJECT)
