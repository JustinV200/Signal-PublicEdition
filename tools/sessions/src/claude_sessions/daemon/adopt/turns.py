"""TurnTracker: when a live session's turn ends, judged from its registry status and transcript.

A live session reports no turn results to anyone but the process that owns
it, so a turn's end is read from the registry: status "busy" then "idle".
Output in the transcript also counts as busy, since a short turn can start
and end between two polls. A message sent while the session is idle shows
"busy" about a second later, so an idle reading right after a send isn't an
end. The status also goes idle a moment before the turn's last reply lands
in the transcript (adopt-live-session.md, evidence 3: idle at 2.2 s, reply at
2.3 s), so a turn ends only after TURN_END_QUIET_S of idle polls with no new
output. If the session never starts a turn for it, the turn fails after
TURN_START_TIMEOUT_S rather than leaving the agent "working" for good.
"""

from collections.abc import Callable

from claude_sessions.agents import AgentEvent, AssistantText, TurnEnded

IDLE_STATUS = "idle"
TURN_START_TIMEOUT_S = 30.0
# About four polls: idle this long with nothing new in the transcript ends the turn.
TURN_END_QUIET_S = 1.0
NO_TURN_DETAIL = "the live session didn't start a turn for the message"


class TurnTracker:
    """Follows one live session's turns from its polled status."""

    def __init__(self, clock: Callable[[], float]) -> None:
        """Start with no turn running.

        Args:
            clock: Monotonic seconds, for the start timeout.
        """
        self._clock = clock
        self._is_busy = False
        self._sent_at: float | None = None
        # When a busy session was first seen idle with nothing new, or None.
        self._quiet_since: float | None = None
        self._last_text = ""

    def sent(self) -> None:
        """A message was just delivered: expect a turn to start."""
        self._sent_at = self._clock()

    def observe(self, status: str, events: list[AgentEvent], session_id: str) -> TurnEnded | None:
        """Take one poll's reading and say whether a turn just ended.

        Args:
            status: The registry status ("busy" or "idle"; anything else counts as busy).
            events: What the transcript gained since the last poll.
            session_id: The session's current Claude session id.

        Returns:
            The ended turn, or None.
        """
        texts = [event.text for event in events if isinstance(event, AssistantText)]
        if texts:
            self._last_text = texts[-1]
        if status != IDLE_STATUS or events:
            self._is_busy, self._sent_at, self._quiet_since = True, None, None
            return None
        if self._is_busy:
            return self._end_when_quiet(session_id)
        if self._sent_at is not None and self._clock() - self._sent_at > TURN_START_TIMEOUT_S:
            self._sent_at = None
            return self._ended(session_id, error_detail=NO_TURN_DETAIL)
        return None

    def _end_when_quiet(self, session_id: str) -> TurnEnded | None:
        """End a busy turn once it has been idle, with no new output, for TURN_END_QUIET_S."""
        now = self._clock()
        if self._quiet_since is None:
            self._quiet_since = now
        if now - self._quiet_since < TURN_END_QUIET_S:
            return None
        self._is_busy, self._quiet_since = False, None
        return self._ended(session_id, error_detail=None)

    def _ended(self, session_id: str, error_detail: str | None) -> TurnEnded:
        """The TurnEnded for the turn that just finished (or never started)."""
        final_text, self._last_text = self._last_text, ""
        return TurnEnded(
            session_id=session_id,
            final_text="" if error_detail else final_text,
            is_error=error_detail is not None,
            error_detail=error_detail,
            # Live sessions report their cost only to their own process.
            session_total_cost_usd=None,
        )
