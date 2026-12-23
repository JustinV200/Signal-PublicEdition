"""Public API of trading_desk.agents.decider: the Opus decider's calls and its trade types."""

from trading_desk.agents.decider.call import AgentRunner, CallConfig, RoleSpec
from trading_desk.agents.decider.decide import DeciderConfig, DeciderOutput, decide, revise
from trading_desk.agents.decider.parse import parse_trades
from trading_desk.agents.decider.prompts import RESEARCH_NUDGE, RESEARCH_PARAGRAPH
from trading_desk.agents.decider.reasoning import (
    REASONING_CAPS,
    reasoning_fields,
    reasoning_text,
)
from trading_desk.agents.decider.research_ask import (
    STATUS_ANSWERED,
    STATUS_UNAVAILABLE,
    ResearchAnswer,
    ResearchRequest,
    parse_research_requests,
    question_key,
    with_findings,
)
from trading_desk.agents.decider.stance import STANCES, stance_for, with_stance
from trading_desk.agents.decider.trade import (
    SOURCE_UNKNOWN,
    USAGE_OUT_ACTIONS,
    USAGE_OUT_HOLD,
    USAGE_OUT_SELL,
    ProposedTrade,
    Thesis,
    trade_view,
)

__all__ = [
    "RESEARCH_NUDGE",
    "RESEARCH_PARAGRAPH",
    "REASONING_CAPS",
    "SOURCE_UNKNOWN",
    "STANCES",
    "STATUS_ANSWERED",
    "STATUS_UNAVAILABLE",
    "USAGE_OUT_ACTIONS",
    "USAGE_OUT_HOLD",
    "USAGE_OUT_SELL",
    "AgentRunner",
    "CallConfig",
    "DeciderConfig",
    "DeciderOutput",
    "ProposedTrade",
    "ResearchAnswer",
    "ResearchRequest",
    "RoleSpec",
    "Thesis",
    "decide",
    "parse_research_requests",
    "parse_trades",
    "question_key",
    "reasoning_fields",
    "reasoning_text",
    "revise",
    "stance_for",
    "trade_view",
    "with_findings",
    "with_stance",
]
