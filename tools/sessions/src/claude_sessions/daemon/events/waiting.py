"""WaitingRequests: the approvals and questions still waiting, for a console that subscribes late.

A console that restarts has lost its cards. The daemon still waits for their answers, so a
console's snapshot ends with them, each with the time it was first asked.
"""

from datetime import UTC, datetime
from typing import Any

KINDS = frozenset({"approval", "question"})
ENDED = "_resolved"
# Who gets them: the console's `subscribe` client kind. It is also the one subscriber that shows
# private agents. Everyone else may pass text on.
CONSOLE_CLIENT = "console"


class WaitingRequests:
    """The unanswered `approval` and `question` events, oldest first."""

    def __init__(self) -> None:
        """Start with none."""
        self._events: dict[str, dict[str, Any]] = {}

    def add(self, event: dict[str, Any]) -> None:
        """Take one published event into account; only requests and their ends matter.

        Args:
            event: An event as EventBus.publish stamped it.
        """
        kind, event_id = event["type"], event.get("id")
        if event_id is None:
            return  # Nothing to match an answer to, so nothing to hold.
        if kind in KINDS:
            self._events[event_id] = {**event, "asked_at": _now()}
        elif kind.removesuffix(ENDED) in KINDS:
            self._events.pop(event_id, None)

    def forget(self, agent_id: str) -> None:
        """Drop a removed agent's requests: nobody is left to answer them."""
        self._events = {k: v for k, v in self._events.items() if v.get("agent") != agent_id}

    def lines(self) -> list[dict[str, Any]]:
        """The waiting events, each with `asked_at` (ISO 8601, UTC)."""
        return list(self._events.values())


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")
