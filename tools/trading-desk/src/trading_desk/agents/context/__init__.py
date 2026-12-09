"""Public API of trading_desk.agents.context: the decider's input pack and its prompt text."""

from trading_desk.agents.context.facts import NewsFacts, PriceSummary, news_facts, pct_move
from trading_desk.agents.context.pack import (
    TRIGGER_EOD,
    TRIGGER_ESCALATION,
    TRIGGER_INTERRUPT,
    TRIGGER_PREMARKET,
    TRIGGERS,
    BookNumbers,
    ContextPack,
    CoreLine,
    DayTradeLine,
    FlagLine,
    OpenTradeLine,
    PositionLine,
    WatchEntry,
)
from trading_desk.agents.context.render import render_pack
from trading_desk.agents.context.research import ResearchBrief, ResearchIdea

__all__ = [
    "TRIGGERS",
    "TRIGGER_EOD",
    "TRIGGER_ESCALATION",
    "TRIGGER_INTERRUPT",
    "TRIGGER_PREMARKET",
    "BookNumbers",
    "ContextPack",
    "DayTradeLine",
    "CoreLine",
    "FlagLine",
    "NewsFacts",
    "OpenTradeLine",
    "PositionLine",
    "PriceSummary",
    "ResearchBrief",
    "ResearchIdea",
    "WatchEntry",
    "news_facts",
    "pct_move",
    "render_pack",
]
