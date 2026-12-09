"""Public API of trading_desk.agents.research: the once-a-day pre-market web researcher."""

from trading_desk.agents.research.parse import parse_brief
from trading_desk.agents.research.prompt import SPEC, WEB_TOOLS, ResearchInputs
from trading_desk.agents.research.research import run_research
from trading_desk.agents.research.store import load_brief, save_brief

__all__ = [
    "SPEC",
    "WEB_TOOLS",
    "ResearchInputs",
    "load_brief",
    "parse_brief",
    "run_research",
    "save_brief",
]
