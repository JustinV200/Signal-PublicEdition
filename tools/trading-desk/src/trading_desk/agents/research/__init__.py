"""Public API of trading_desk.agents.research: the web researchers (the pre-market run and
the on-demand jobs a decider asks for)."""

from trading_desk.agents.research.ask import ask_research
from trading_desk.agents.research.holdings import parse_holdings
from trading_desk.agents.research.parse import parse_brief
from trading_desk.agents.research.prompt import SPEC, WEB_TOOLS, ResearchInputs
from trading_desk.agents.research.research import run_research
from trading_desk.agents.research.store import load_brief, save_answers, save_brief

__all__ = [
    "SPEC",
    "WEB_TOOLS",
    "ResearchInputs",
    "ask_research",
    "load_brief",
    "parse_brief",
    "parse_holdings",
    "run_research",
    "save_answers",
    "save_brief",
]
