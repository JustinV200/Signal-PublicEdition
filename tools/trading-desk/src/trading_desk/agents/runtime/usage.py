"""detect_usage_out: tells an exhausted Claude usage allowance apart from every other SDK error.

The Agent SDK (0.2.168) reports exhaustion in 4 shapes (spikes.md section 5): a rejected
RateLimitEvent, an AssistantMessage error, an error ResultMessage (HTTP 429 or limit text), and
the ResultError exception raised after that result. Transient overload (5xx, 529) is not
usage-out: the runner retries it instead of firing the usage-out actions (spec 7.11).
"""

import re
from dataclasses import dataclass

from claude_agent_sdk import AssistantMessage, RateLimitEvent, ResultError, ResultMessage

REASON_RATE_LIMIT_EVENT = "rate_limit_event"
REASON_ASSISTANT_ERROR = "assistant_error"
REASON_RESULT_429 = "result_429"
REASON_RESULT_TEXT = "result_text"

REJECTED = "rejected"
# overage_status values that mean the call carries on as pay-as-you-go overage.
OVERAGE_CONTINUES = frozenset({"allowed", "allowed_warning"})
USAGE_ASSISTANT_ERRORS = frozenset({"rate_limit", "billing_error"})
HTTP_TOO_MANY_REQUESTS = 429
# Server-side statuses at or above this are overload or outage, never an exhausted allowance.
FIRST_SERVER_ERROR_STATUS = 500
# The bundled CLI's own wording ("Usage limit reached", "You've hit your ... limit",
# "spend limit reached", "usage limit; resets ...", rate_limit_error).
USAGE_TEXT = re.compile(
    r"usage limit|rate[ _-]?limit|hit your .*limit|limit reached|spend limit|limit.*resets?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class UsageOut:
    """Why a call counts as usage-out.

    Attributes:
        reason: One of the REASON_* constants (which SDK shape matched).
        resets_at: Unix seconds when the limit resets, when the SDK said (rate limit events).
    """

    reason: str
    resets_at: int | None = None


def detect_usage_out(item: object) -> UsageOut | None:
    """Return UsageOut if `item` (an SDK message or exception) means usage is exhausted.

    Args:
        item: Anything the SDK stream yields, or an exception it raised.

    Returns:
        The match, or None for every other message, error or transient overload.
    """
    if isinstance(item, RateLimitEvent):
        info = item.rate_limit_info
        if info.status != REJECTED or info.overage_status in OVERAGE_CONTINUES:
            return None
        return UsageOut(REASON_RATE_LIMIT_EVENT, info.resets_at)
    if isinstance(item, AssistantMessage):
        if item.error in USAGE_ASSISTANT_ERRORS:
            return UsageOut(REASON_ASSISTANT_ERROR)
        return None
    if isinstance(item, ResultMessage) and item.is_error:
        return _from_error_result(item.api_error_status, item.result, item.errors)
    if isinstance(item, ResultError):
        return _from_error_result(item.api_error_status, item.result, item.errors)
    return None


def _from_error_result(
    status: int | None, result: str | None, errors: list[str] | None
) -> UsageOut | None:
    """Match an error result's status, then its text; server-side statuses never match."""
    if status == HTTP_TOO_MANY_REQUESTS:
        return UsageOut(REASON_RESULT_429)
    if status is not None and status >= FIRST_SERVER_ERROR_STATUS:
        return None
    text = "\n".join([result or "", *(errors or [])])
    if USAGE_TEXT.search(text):
        return UsageOut(REASON_RESULT_TEXT)
    return None
