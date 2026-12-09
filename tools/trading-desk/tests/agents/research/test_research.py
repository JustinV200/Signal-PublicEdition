"""The pre-market researcher: web tools on its call, hostile answers validated, briefs stored."""

import asyncio
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from typing import Any

from trading_desk.agents.decider import CallConfig
from trading_desk.agents.research import (
    WEB_TOOLS,
    ResearchInputs,
    load_brief,
    run_research,
    save_brief,
)
from trading_desk.agents.runtime import AgentRequest, AgentResult, DecisionLog
from trading_desk.store import IN_MEMORY, open_db

DAY = date(2026, 12, 9)
INPUTS = ResearchInputs(DAY, ("SPY", "NVDA", "AMD", "TSLA", "META", "AAPL"), ("BTC/USD",), (), ())


def _idea(symbol: str, **changes: Any) -> dict[str, Any]:
    """A valid idea as the model would write it; changes override keys."""
    idea = {
        "symbol": symbol, "side": "long", "thesis": "beat", "catalyst": "earnings 12-09",
        "why_not_priced_in": "reported after close", "entry_note": "on open", "stop": 90,
        "target": "120.5", "horizon": "swing", "confidence": 0.6,
        "sources": ["https://news.example/a", "javascript:alert(1)"],
    }  # fmt: skip
    return idea | changes


def _run(output: dict[str, Any]) -> tuple[Any, list[AgentRequest]]:
    """run_research on a fake run_agent that answers output; returns (brief, requests)."""
    requests: list[AgentRequest] = []

    async def fake(request: AgentRequest, log: DecisionLog) -> AgentResult:
        requests.append(request)
        return AgentResult(output, "call1")

    config = CallConfig("opus", 1200, DecisionLog(Path("unused"), []), run=fake)
    return asyncio.run(run_research(INPUTS, config)), requests


def test_research_call_has_web_tools_and_keeps_only_valid_watchlist_ideas():
    ideas = [
        _idea("nvda", thesis="x" * 2000),  # lower case is fine; text is capped
        _idea("PWN"),  # not on a watchlist
        _idea("NVDA"),  # a second idea on the same symbol
        _idea("AMD", side="buy"),
        _idea("TSLA", confidence=True),
        _idea("META", stop="abc"),
        _idea("SPY<script>"),
        "not an idea",
        _idea("BTCUSD", stop=None, side="short"),  # crypto matched across spellings
        _idea("AAPL"),
        _idea("SPY"),
    ]
    brief, (request,) = _run({"ideas": ideas, "market_note": " risk-on "})
    assert request.allowed_tools == WEB_TOOLS and request.timeout_seconds == 1200
    assert [i.symbol for i in brief.ideas] == ["NVDA", "BTC/USD", "AAPL", "SPY"]
    nvda, btc = brief.ideas[0], brief.ideas[1]
    assert len(nvda.thesis) == 500 and (nvda.stop, nvda.target) == (D(90), D("120.5"))
    assert nvda.sources == ("https://news.example/a",)
    assert (btc.side, btc.stop) == ("short", None)
    assert brief.market_note == "risk-on"


def test_brief_round_trips_through_desk_db():
    brief, _ = _run({"ideas": [_idea("NVDA"), _idea("BTC/USD")], "market_note": "calm"})
    db = open_db(IN_MEMORY)
    save_brief(db, brief)
    save_brief(db, brief)  # a rerun the same day replaces the row
    assert load_brief(db, DAY) == brief
    assert load_brief(db, date(2026, 12, 10)) is None
