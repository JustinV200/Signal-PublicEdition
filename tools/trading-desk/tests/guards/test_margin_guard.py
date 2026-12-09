"""Buying-power / intraday-margin boundary table (spec 7.3 acceptance)."""

from decimal import Decimal as D

import pytest

from trading_desk.guards import ALLOW, REJECT

CRYPTO = {"asset_class": "crypto"}
OPTION = {"asset_class": "option"}
SHORT = {"side": "short"}
CLOSE = {"side": "sell", "is_opening": False}

# (book, state changes, intent changes, action, rule that rejects)
MARGIN_CASES = [
    ("aggressive", {"buying_power": D(500)}, {"est_cost": D(500)}, ALLOW, None),
    ("aggressive", {"buying_power": D(500)}, {"est_cost": D("500.01")}, REJECT, "buying_power"),
    # Crypto is checked against non-marginable buying power, not buying_power.
    (
        "aggressive",
        {"non_marginable_buying_power": D(50)},
        {**CRYPTO, "est_cost": D(50)},
        ALLOW,
        None,
    ),
    (
        "aggressive",
        {"non_marginable_buying_power": D(50)},
        {**CRYPTO, "est_cost": D("50.01")},
        REJECT,
        "buying_power",
    ),
    (
        "aggressive",
        {"options_buying_power": D(100)},
        {**OPTION, "est_cost": D("100.01")},
        REJECT,
        "buying_power",
    ),
    # No shorts and no margin under margin_min_equity ($2,000).
    ("aggressive", {"equity": D("1999.99")}, SHORT, REJECT, "margin_min_equity"),
    ("aggressive", {"equity": D(2000)}, SHORT, ALLOW, None),
    (
        "aggressive",
        {"equity": D("1999.99"), "non_marginable_buying_power": D(500)},
        {"est_cost": D("500.01")},
        REJECT,
        "buying_power",
    ),
    (
        "aggressive",
        {"equity": D(2000), "non_marginable_buying_power": D(500)},
        {"est_cost": D("500.01")},
        ALLOW,
        None,
    ),
    # Balanced has no margin at any equity: cash only.
    (
        "balanced",
        {"non_marginable_buying_power": D(500)},
        {"est_cost": D("500.01")},
        REJECT,
        "buying_power",
    ),
    # Leverage is never assumed past equity x intraday_multiplier_max (4).
    (
        "aggressive",
        {"equity": D(2000), "buying_power": D(9000)},
        {"est_cost": D("8000.01")},
        REJECT,
        "buying_power",
    ),
    # An open margin deficit blocks every new entry; exits still go out.
    ("aggressive", {"has_margin_deficit": True}, {}, REJECT, "margin_deficit"),
    ("aggressive", {"has_margin_deficit": True}, CLOSE, ALLOW, None),
]


@pytest.mark.parametrize(
    ("book", "state_changes", "intent_changes", "action", "rule"), MARGIN_CASES
)
def test_buying_power_boundaries(decide, book, state_changes, intent_changes, action, rule):
    decision = decide(book, state_changes, intent_changes)
    assert decision.action == action
    rules = [reason.rule for reason in decision.reasons]
    assert (rule in rules) if rule else rules == []
