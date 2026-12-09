"""Public API of trading_desk.agents.runtime: run one model call, detect usage-out, log it."""

from trading_desk.agents.runtime.decision_log import DecisionLog
from trading_desk.agents.runtime.errors import (
    AgentError,
    AgentFailed,
    AgentTimeout,
    BadAgentOutput,
    UsageExhausted,
)
from trading_desk.agents.runtime.output import OutputSchema
from trading_desk.agents.runtime.request import AgentRequest, AgentResult
from trading_desk.agents.runtime.runner import run_agent
from trading_desk.agents.runtime.untrusted import UNTRUSTED_RULE, frame_untrusted
from trading_desk.agents.runtime.usage import UsageOut, detect_usage_out

__all__ = [
    "UNTRUSTED_RULE",
    "AgentError",
    "AgentFailed",
    "AgentRequest",
    "AgentResult",
    "AgentTimeout",
    "BadAgentOutput",
    "DecisionLog",
    "OutputSchema",
    "UsageExhausted",
    "UsageOut",
    "detect_usage_out",
    "frame_untrusted",
    "run_agent",
]
