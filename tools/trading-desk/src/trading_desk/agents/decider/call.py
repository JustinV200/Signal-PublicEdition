"""CallConfig and RoleSpec: how one role's model call is made, and what the role is.

Shared by the decider and the day reviewer, so each role is configured the same way and
tests swap run_agent for a fake in one place. RoleSpec is fixed per role (its prompt and
answer schema); CallConfig comes from Settings (model, timeout) and the daemon (log).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from trading_desk.agents.runtime import AgentRequest, AgentResult, DecisionLog, run_agent

type AgentRunner = Callable[[AgentRequest, DecisionLog], Awaitable[AgentResult]]


@dataclass(frozen=True)
class RoleSpec:
    """One kind of call: the role name, its system prompt, answer schema and tools.

    Attributes:
        role: The decision-log role, e.g. "decider".
        system_prompt: The role's instructions (run_agent appends its own rules).
        schema: Top-level answer keys and their types (see runtime OutputSchema).
        allowed_tools: SDK tools the role may use; empty (the default) means none.
    """

    role: str
    system_prompt: str
    schema: dict
    allowed_tools: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class CallConfig:
    """One role's call settings.

    Attributes:
        model: Settings.models.decider or .reviewer.
        timeout_seconds: Settings.models.call_timeout_seconds.
        log: The decision log every call is written to.
        run: run_agent; tests pass a fake.
    """

    model: str
    timeout_seconds: float
    log: DecisionLog
    run: AgentRunner = run_agent

    async def call(self, spec: RoleSpec, user_content: str, packet_id: str) -> AgentResult:
        """Run one `spec` call on `user_content`, logged under `packet_id`.

        Raises:
            AgentError: Whatever run_agent raises (UsageExhausted included).
        """
        request = AgentRequest(
            role=spec.role,
            model=self.model,
            system_prompt=spec.system_prompt,
            user_content=user_content,
            schema=spec.schema,
            packet_id=packet_id,
            timeout_seconds=self.timeout_seconds,
            allowed_tools=spec.allowed_tools,
        )
        return await self.run(request, self.log)
