"""Public API of daemon.usage_guard: the usage-tool check behind create_manager."""

from claude_sessions.daemon.usage_guard.check import (
    UNAVAILABLE,
    UsageLimits,
    UsageVerdict,
    check_usage,
    usage_limits,
)
from claude_sessions.daemon.usage_guard.enforce import (
    enforce_usage_guard,
    guard_verdict,
    spends_usage,
)

__all__ = [
    "UNAVAILABLE",
    "UsageLimits",
    "UsageVerdict",
    "check_usage",
    "enforce_usage_guard",
    "guard_verdict",
    "spends_usage",
    "usage_limits",
]
