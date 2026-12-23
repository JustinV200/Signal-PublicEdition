"""parse_trades: decider JSON -> exact Proposals; malformed items dropped, never fatal."""

from decimal import Decimal as D
from typing import Any

import pytest

from trading_desk.agents.decider import parse_trades

# (top-level changes, thesis changes, is_valid)
CASES = [
    ({}, {}, True),
    ({"qty": None, "notional": "50.25", "side": "BUY"}, {}, True),
    ({"order_type": "limit", "limit_price": 0.1}, {}, True),
    ({"qty": "ten"}, {}, False),
    ({"qty": True}, {}, False),
    ({"qty": -1}, {}, False),
    ({"notional": 50}, {}, False),  # qty and notional both set
    ({"order_type": "limit"}, {}, False),  # no limit price
    ({"side": "short"}, {}, False),
    ({"extended_hours": "yes"}, {}, False),
    ({}, {"probability": 1.5}, False),
    ({}, {"usage_out": "panic"}, False),
    ({}, {"stop": "NaN"}, False),
    ({"thesis": None}, {}, False),
    ({"qty": "1e999999"}, {}, False),  # finite Decimal, but overflows arithmetic
    ({}, {"expected_gain_pct": 1e999}, False),  # JSON 1e999 parses to inf
    # An opening trade must say why it isn't priced in; only a close-only trade may not.
    ({}, {"priced_in": None}, False),
    ({}, {"priced_in": "  "}, False),
    ({"close_only": True}, {"priced_in": None}, True),
]


@pytest.mark.parametrize(("changes", "thesis_changes", "is_valid"), CASES)
def test_items_convert_or_drop_without_breaking_the_batch(
    trade_item: Any, changes: dict, thesis_changes: dict, is_valid: bool
) -> None:
    item = trade_item(**changes)
    if thesis_changes:
        item["thesis"] |= thesis_changes
    trades, dropped = parse_trades([item, "buy XYZ", trade_item(symbol="abc")], "c1")
    assert [t.proposal.symbol for t in trades] == (["XYZ", "ABC"] if is_valid else ["ABC"])
    assert len(dropped) == (1 if is_valid else 2)
    # Ids are unique per item and keep the item's index, even after a drop.
    assert trades[-1].proposal.proposal_id == "c1#2"


def test_numbers_are_exact_and_code_owns_the_leveraged_flag(trade_item: Any) -> None:
    item = trade_item(symbol="tqqq", qty=0.1, is_leveraged_etf=False)
    (trade,), _ = parse_trades([item], "c1", leveraged_etfs={"TQQQ"})
    proposal = trade.proposal
    assert proposal.qty == D("0.1") and proposal.stop == D(9) and proposal.target == D(12)
    assert proposal.is_leveraged_etf and proposal.ev_pct == 5 and proposal.probability == 0.7
    assert trade.thesis.usage_out == "sell" and trade.call_id == "c1"


@pytest.mark.parametrize(
    ("thesis_changes", "expected"),
    [
        (
            {"catalyst": " c ", "why": "w", "risks": "r", "exit_plan": "e", "sizing": "s"},
            ("c", "w", "r", "e", "s"),
        ),
        ({}, ("", "", "", "", "")),
        ({"catalyst": 42, "why": None}, ("", "", "", "", "")),
        ({"why": "a\n\n b"}, ("", "a b", "", "", "")),
        ({"catalyst": "x" * 200}, ("x" * 117 + "...", "", "", "", "")),
    ],
)
def test_reasoning_fields_are_kept_trimmed_or_blank(
    trade_item: Any, thesis_changes: dict, expected: tuple
) -> None:
    """Display-only fields never drop a trade: bad ones become blank, long ones are cut."""
    item = trade_item()
    item["thesis"] |= thesis_changes
    (trade,), dropped = parse_trades([item], "c1")
    thesis = trade.thesis
    assert not dropped
    assert (thesis.catalyst, thesis.why, thesis.risks, thesis.exit_plan, thesis.sizing) == expected
