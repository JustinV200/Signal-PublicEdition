"""Public API of trading_desk.agents.decider: the Opus decider's calls and its trade types."""

from trading_desk.agents.decider.call import AgentRunner, CallConfig, RoleSpec
from trading_desk.agents.decider.decide import DeciderConfig, DeciderOutput, decide, revise
from trading_desk.agents.decider.parse import parse_trades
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
    "SOURCE_UNKNOWN",
    "STANCES",
    "USAGE_OUT_ACTIONS",
    "USAGE_OUT_HOLD",
    "USAGE_OUT_SELL",
    "AgentRunner",
    "CallConfig",
    "DeciderConfig",
    "DeciderOutput",
    "ProposedTrade",
    "RoleSpec",
    "Thesis",
    "decide",
    "parse_trades",
    "revise",
    "stance_for",
    "trade_view",
    "with_stance",
]
