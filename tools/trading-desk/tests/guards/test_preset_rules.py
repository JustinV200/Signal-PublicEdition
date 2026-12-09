"""Preset rules table (spec 7.1): position size clips, instruments, options level, threshold."""

from decimal import Decimal as D

import pytest

from trading_desk.guards import ALLOW, CLIP, REJECT

SMALL = {"equity": D(1000)}  # conservative's 10% cap is then $100

# (book, state changes, intent changes, action, new size, rule)
PRESET_CASES = [
    # Spec 7.1 acceptance: a 30% position on conservative is clipped, with the reason logged.
    ("conservative", SMALL, {"qty": D(30), "est_cost": D(300)}, CLIP, D(10), "max_per_position"),
    (
        "conservative",
        SMALL,
        {"qty": D("0.5"), "est_cost": D(300)},
        CLIP,
        D("0.166666666"),
        "max_per_position",
    ),
    (
        "conservative",
        SMALL,
        {"qty": None, "notional": D(300), "est_cost": D(300)},
        CLIP,
        D(100),
        "max_per_position",
    ),
    ("conservative", SMALL, {"est_cost": D(100)}, ALLOW, None, None),  # exactly at 10%
    # What's already held counts; no room left means reject.
    ("conservative", SMALL, {"position_value": D(100)}, REJECT, None, "max_per_position"),
    ("conservative", {}, {"asset_class": "option"}, REJECT, None, "instrument"),
    ("conservative", {}, {"asset_class": "crypto"}, REJECT, None, "instrument"),
    ("balanced", {}, {"asset_class": "crypto"}, ALLOW, None, None),
    # Crypto clips fractionally even from a whole-coin qty (25% of $1,000 = $250).
    (
        "balanced",
        SMALL,
        {"asset_class": "crypto", "qty": D(3), "est_cost": D(300)},
        CLIP,
        D("2.5"),
        "max_per_position",
    ),
    ("balanced", {}, {"is_leveraged_etf": True}, REJECT, None, "instrument"),
    ("balanced", {}, {"side": "short"}, REJECT, None, "instrument"),
    # Only stocks and ETFs can be shorted, even on aggressive.
    ("aggressive", {}, {"asset_class": "option", "side": "short"}, REJECT, None, "instrument"),
    ("aggressive", {}, {"asset_class": "crypto", "side": "short"}, REJECT, None, "instrument"),
    (
        "aggressive",
        {"options_trading_level": 1},
        {"asset_class": "option"},
        REJECT,
        None,
        "options_level",
    ),
    ("aggressive", {"options_trading_level": 2}, {"asset_class": "option"}, ALLOW, None, None),
    # Threshold is strictly above (EV > 2%, p > 0.6); missing numbers fail; aggressive has none.
    ("conservative", {}, {"ev_pct": 2.01, "probability": 0.61}, ALLOW, None, None),
    ("conservative", {}, {"ev_pct": 2.0, "probability": 0.9}, REJECT, None, "threshold"),
    ("conservative", {}, {"ev_pct": 5.0, "probability": 0.6}, REJECT, None, "threshold"),
    ("balanced", {}, {"ev_pct": None}, REJECT, None, "threshold"),
    ("aggressive", {}, {"ev_pct": None, "probability": None}, ALLOW, None, None),
]


@pytest.mark.parametrize(
    ("book", "state_changes", "intent_changes", "action", "new_size", "rule"), PRESET_CASES
)
def test_preset_rules(decide, book, state_changes, intent_changes, action, new_size, rule):
    decision = decide(book, state_changes, intent_changes)
    assert decision.action == action
    assert decision.new_size == new_size
    rules = [reason.rule for reason in decision.reasons]
    assert (rule in rules) if rule else rules == []
