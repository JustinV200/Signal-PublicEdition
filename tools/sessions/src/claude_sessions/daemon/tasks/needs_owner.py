"""NeedsOwner: the part of AgentTable behind "a manager says it needs the owner".

A mixin of daemon.agent_table.AgentTable, which supplies _sessions and _deps and
creates last_raised and needs_owner_told. The flag itself is
SessionRecord.needs_owner_at.
"""

import math

from claude_sessions.text import format_local_time

_RAISED = "Needs the owner."
_CLEARED = "No longer needs the owner."


class NeedsOwner:
    """Raising the flag and saying that it changed."""

    def next_needs_owner_at(self, agent_id: str) -> float:
        """The time for a new raise: now, but always a later second than any raise before.

        Pages see whole seconds, so two raises must never show the same one, also
        after a clear within that second.
        """
        current = self._sessions[agent_id].record.needs_owner_at or 0
        floor = math.floor(max(self.last_raised, current)) + 1
        self.last_raised = max(self._deps.clock(), floor)
        return self.last_raised

    def publish_needs_owner(self, agent_id: str) -> None:
        """Publish a raise or a clear, after it was saved. No name or text of the agent.

        A clear also forgets that main was told, so the next raise tells it again.
        """
        raised_at = self._sessions[agent_id].record.needs_owner_at
        if raised_at is None:
            self.needs_owner_told.discard(agent_id)
        note = {
            "text": _CLEARED if raised_at is None else _RAISED,
            "priority": "low",
            "needs_owner_at": None if raised_at is None else format_local_time(raised_at),
        }
        self._deps.bus.publish(agent_id, None, "note", note)
