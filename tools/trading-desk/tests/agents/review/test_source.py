"""trade_source: what started a trade, from the decision's trigger and flags (code only)."""

from dataclasses import replace
from datetime import date

import pytest

from trading_desk.agents.context import FlagLine, ResearchBrief, ResearchIdea
from trading_desk.agents.review import trade_source


def _flag(symbol: str, kind: str) -> FlagLine:
    return FlagLine(symbol, kind, "detail", 50)


@pytest.mark.parametrize(
    ("trigger", "flags", "symbol", "source"),
    [
        # Any news flag on the symbol wins over its other flags.
        ("escalation", [("XYZ", "big_move"), ("XYZ", "news_hit")], "XYZ", "news"),
        ("escalation", [("XYZ", "volume_spike"), ("XYZ", "near_stop")], "XYZ", "near_stop"),
        ("escalation", [("XYZ", "volume_spike"), ("XYZ", "big_move")], "XYZ", "big_move"),
        ("escalation", [("XYZ", "volume_spike"), ("XYZ", "day_move")], "XYZ", "day_move"),
        # A fresh report ranks just under news; an upcoming one under everything.
        (
            "escalation",
            [("XYZ", "near_stop"), ("XYZ", "earnings_reported")],
            "XYZ",
            "earnings_reported",
        ),
        ("escalation", [("XYZ", "earnings_soon"), ("XYZ", "volume_spike")], "XYZ", "volume_spike"),
        ("escalation", [("XYZ", "earnings_soon")], "XYZ", "earnings_soon"),
        # An option counts as its underlying; crypto matches across spellings.
        ("escalation", [("TSLA", "news_hit")], "TSLA261218C00300000", "news"),
        ("escalation", [("BTC/USD", "near_target")], "BTCUSD", "near_target"),
        # Another symbol's flags don't count: a scheduled trigger names it, else "other".
        ("escalation", [("ABC", "news_hit")], "XYZ", "other"),
        ("premarket", [], "XYZ", "premarket"),
        ("eod", [("ABC", "news_hit")], "XYZ", "eod"),
    ],
)
def test_source_follows_flag_precedence_then_trigger(pack, trigger, flags, symbol, source):
    decision = replace(pack, trigger=trigger, flags=tuple(_flag(s, k) for s, k in flags))
    assert trade_source(decision, symbol) == source


@pytest.mark.parametrize(
    ("flag", "source"),
    [
        # A research idea on the symbol ranks below day_move and above volume_spike.
        ("day_move", "day_move"),
        ("volume_spike", "research"),
    ],
)
def test_research_idea_ranks_between_day_move_and_volume_spike(pack, flag, source):
    idea = ResearchIdea("XYZ", "long", "t", "c", "w", "", None, None, "day", 0.5, ())
    brief = ResearchBrief(date(2026, 12, 7), "", (idea,))
    decision = replace(pack, flags=(_flag("XYZ", flag),), research=brief)
    assert trade_source(decision, "XYZ") == source
