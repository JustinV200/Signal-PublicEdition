"""The errors run_agent raises. Callers branch on the type: usage-out fires spec 7.11's actions.

All share AgentError, so `except AgentError` catches every failed model call.
"""

from trading_desk.agents.runtime.usage import UsageOut


class AgentError(Exception):
    """A model call failed. Base of every run_agent error."""


class UsageExhausted(AgentError):
    """The Claude usage allowance is out (spikes.md section 5): stop trading, run usage-out.

    Attributes:
        usage: Which SDK shape matched and, when known, when the limit resets.
    """

    def __init__(self, usage: UsageOut) -> None:
        self.usage = usage
        super().__init__(f"usage exhausted ({usage.reason}, resets_at={usage.resets_at})")


class AgentTimeout(AgentError):
    """The call passed its wall-clock timeout without the SDK reporting usage-out."""


class AgentFailed(AgentError):
    """The SDK or CLI reported an error that isn't usage-out.

    Attributes:
        is_transient: True for overload/outage (HTTP 5xx, 529, server_error), which is
            worth one retry; False for auth, bad request, max turns and the like.
    """

    def __init__(self, message: str, *, is_transient: bool) -> None:
        self.is_transient = is_transient
        super().__init__(message)


class BadAgentOutput(AgentError):
    """The model answered, but not with JSON matching the caller's schema.

    Attributes:
        text: The raw answer, for the decision log.
    """

    def __init__(self, message: str, text: str) -> None:
        self.text = text
        super().__init__(message)
