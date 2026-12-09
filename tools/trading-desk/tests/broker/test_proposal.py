"""Proposal refuses a malformed order before anything is read or sent."""

from decimal import Decimal as D

import pytest

from trading_desk.broker import Proposal

BASE = {
    "proposal_id": "run-1#0",
    "symbol": "XYZ",
    "asset_class": "equity",
    "side": "buy",
    "stop": D(9),
    "target": D(12),
    "qty": D(1),
}

BAD = [
    {"proposal_id": " "},
    {"side": "hold"},
    {"order_type": "limit"},  # no price
    {"qty": None},  # neither size
    {"notional": D(5)},  # both sizes
    {"qty": D(0)},
    {"qty": 1.5},
    {"order_type": "limit", "limit_price": 10.0},
    {"order_type": "limit", "limit_price": D(0)},
    {"stop": 9.0},
    {"stop": D(-1)},
    {"target": 12.0},
    {"target": D(0)},
    {"asset_class": "future"},
]


@pytest.mark.parametrize("changes", BAD)
def test_malformed_proposal_is_refused(changes):
    with pytest.raises(ValueError):
        Proposal(**(BASE | changes))
