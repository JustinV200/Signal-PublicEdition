"""AcpProfile: the facts about one CLI that speaks ACP (how to start it, what it means).

Every rule that must hold for any agent is in the generic code beside this file, which never
relies on the agent behaving. A profile that is wrong or silent gets a refusal or an ended
turn, never an approval.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from claude_sessions.agents.adapter import CallLogger, LaunchSpec, ToolCallDecider


@dataclass(frozen=True)
class Launched:
    """How to run one agent.

    Attributes:
        argv: The command.
        env: Its whole environment, the marker aside.
        mcp_servers: ACP McpServer entries for session/new and session/resume.
        notice: Words for the conversation before its first reply, or "".
    """

    argv: tuple[str, ...]
    env: Mapping[str, str]
    mcp_servers: tuple[dict, ...]
    notice: str = ""


class Answerer(Protocol):
    """Judges one session's permission requests."""

    async def allows(self, tool_call: Mapping) -> bool:
        """Whether this request's toolCall may run; raising refuses."""
        ...

    def why_refused(self, tool_call: Mapping) -> str:
        """Words for the model about a refused call, or "". Optional."""
        ...

    def see(self, update: Mapping) -> None:
        """Every session/update of the session in use, in order."""
        ...


class AcpProfile(Protocol):
    """One ACP agent.

    Attributes:
        name: Short id shown in refusals.
    """

    name: str

    async def prepare(self, spec: LaunchSpec) -> Launched:
        """Write what the CLI needs and say how to start it."""
        ...

    def is_session_id(self, text: str) -> bool:
        """Whether text is an id this CLI issues (and so can resume)."""
        ...

    def answerer(
        self, spec: LaunchSpec, decide: ToolCallDecider, log_call: CallLogger | None
    ) -> Answerer:
        """The gate for a session launched on spec."""
        ...

    def overrun_pid(self, update: Mapping) -> int | None:
        """The pid of a command this update shows now running in the background, else None.

        0 when it is in the background without a usable pid: it can't be stopped, so the
        turn fails.
        """
        ...

    def is_retry(self, update: Mapping) -> bool:
        """Whether this update says the model server didn't answer (clearing the notice isn't)."""
        ...

    def compaction(self, update: Mapping) -> str | None:
        """ "completed" or "failed" when this update ends a compaction, else None."""
        ...

    def error_words(self, data: object) -> str | None:
        """The owner's words for a prompt's error reply with this data, else None."""
        ...

    def model_value(self, model: str) -> str:
        """The value of the CLI's "model" option for a bare model name."""
        ...
