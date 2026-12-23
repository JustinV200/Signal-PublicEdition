"""The usage check before a room spends anything: refuses, and tells nobody but the caller.

Part of daemon/rooms. Deliberately not `enforce_usage_guard`: on a pause that queues a prompt to
main, so another room member could make main run turns on this PC's account.
"""

from collections.abc import Awaitable, Callable

from claude_sessions.config import Settings
from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.usage_guard import guard_verdict, spends_usage

# The guard's code when the usage tool can't be asked. Its words offer force=true, which a room
# turn doesn't have, so we say our own.
UNAVAILABLE = "unavailable"
UNAVAILABLE_WORDS = (
    "couldn't ask the usage tool, so usage is unknown and nothing was started; ask again later, "
    "or fix usage with `setup run usage`"
)

# The settings and the adapter that would run the agent (one that spends nothing passes).
UsageCheck = Callable[[Settings, object], Awaitable[None]]


async def refuse_when_paused(settings: Settings, adapter: object) -> None:
    """Refuse when the usage tool says pause, unless `adapter` spends no usage.

    The owner's cap or "no cap" counts here as for any agent (guard_verdict).

    Raises:
        SessionError: "Usage guard: <why>": the tool's reason, or our words when it can't run.
    """
    if not spends_usage(adapter):
        return
    verdict = await guard_verdict(settings)
    if verdict is not None and verdict.is_pause:
        reason = UNAVAILABLE_WORDS if verdict.code == UNAVAILABLE else verdict.reason
        raise SessionError(f"Usage guard: {reason}")
