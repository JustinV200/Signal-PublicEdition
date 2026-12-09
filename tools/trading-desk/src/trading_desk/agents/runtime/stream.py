"""read_answer: turns one SDK message stream into the final answer text or a typed error.

Usage-out is raised the moment any message shows it (a rejected RateLimitEvent included),
without waiting for the result, since the CLI may otherwise wait hours for the limit to
reset (spikes.md section 5).
"""

from collections.abc import AsyncIterator

from claude_agent_sdk import (
    AssistantMessage,
    ResultError,
    ResultMessage,
    TextBlock,
)

from trading_desk.agents.runtime.errors import AgentError, AgentFailed, UsageExhausted
from trading_desk.agents.runtime.usage import FIRST_SERVER_ERROR_STATUS, detect_usage_out

SUCCESS_SUBTYPE = "success"
SERVER_ERROR = "server_error"


async def read_answer(messages: AsyncIterator[object]) -> str:
    """Read the stream up to its ResultMessage.

    Args:
        messages: What claude_agent_sdk.query yields (or a fake of it).

    Returns:
        The final answer text.

    Raises:
        UsageExhausted: Any message or the SDK's ResultError means usage is out.
        AgentFailed: Any other error result, SDK error or exception, or a stream with no result.
    """
    texts: list[str] = []
    saw_server_error = False
    try:
        async for item in messages:
            usage = detect_usage_out(item)
            if usage is not None:
                raise UsageExhausted(usage)
            if isinstance(item, AssistantMessage):
                saw_server_error = saw_server_error or item.error == SERVER_ERROR
                texts.extend(b.text for b in item.content if isinstance(b, TextBlock))
            elif isinstance(item, ResultMessage):
                return _answer_of(item, texts, saw_server_error)
    except ResultError as error:
        usage = detect_usage_out(error)
        if usage is not None:
            raise UsageExhausted(usage) from error
        transient = saw_server_error or _is_server_status(error.api_error_status)
        raise AgentFailed(f"CLI error result: {error}", is_transient=transient) from error
    except AgentError:
        # Our own UsageExhausted/AgentFailed from the loop body pass through untouched.
        raise
    except Exception as error:
        # ClaudeSDKError, plus the plain Exceptions the SDK raises itself (control request
        # timeout, stream error in _internal/query.py), so every failure is an AgentError
        # and gets a decision-log record.
        raise AgentFailed(f"Agent SDK error: {error}", is_transient=False) from error
    raise AgentFailed("stream ended without a result", is_transient=False)


def _answer_of(message: ResultMessage, texts: list[str], saw_server_error: bool) -> str:
    """The result's text, or AgentFailed if it's an error result (usage-out already ruled out)."""
    if message.is_error or message.subtype != SUCCESS_SUBTYPE:
        transient = saw_server_error or _is_server_status(message.api_error_status)
        detail = message.result or "; ".join(message.errors or []) or message.subtype
        raise AgentFailed(
            f"error result (status {message.api_error_status}): {detail}", is_transient=transient
        )
    # The result's text is the final answer; the assistant text is a fallback.
    return message.result if message.result is not None else "\n".join(texts)


def _is_server_status(status: int | None) -> bool:
    """True for HTTP 5xx and 529 (overloaded): transient, worth a retry."""
    return status is not None and status >= FIRST_SERVER_ERROR_STATUS
