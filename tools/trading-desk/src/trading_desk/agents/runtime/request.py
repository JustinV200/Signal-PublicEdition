"""AgentRequest and AgentResult: what one model call takes and gives back."""

from dataclasses import dataclass, field
from typing import Any

from trading_desk.agents.runtime.output import OutputSchema


@dataclass(frozen=True)
class AgentRequest:
    """One model call.

    Attributes:
        role: The agent role ("triage", "decider", "reviewer", "research"), for the log.
        model: SDK model alias or id (Settings.models.<role>).
        system_prompt: The role's instructions; the JSON reply instruction is appended.
        user_content: The prompt. Frame untrusted text with frame_untrusted first.
        schema: Required answer keys -> accepted types.
        packet_id: Links the call to its flag batch / decision packet in the log.
        timeout_seconds: Wall-clock cap per attempt (Settings.models.call_timeout_seconds).
        allowed_tools: Tools the model may use; empty means none at all.
    """

    role: str
    model: str
    system_prompt: str
    user_content: str
    schema: OutputSchema
    packet_id: str
    timeout_seconds: float
    allowed_tools: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class AgentResult:
    """A successful call.

    Attributes:
        output: The parsed JSON answer, every schema key present.
        call_id: The decision-log id of this call; pass it to DecisionLog.log_orders.
    """

    output: dict[str, Any]
    call_id: str
