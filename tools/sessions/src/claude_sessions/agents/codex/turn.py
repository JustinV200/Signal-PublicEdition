"""CodexTurn: the state of one turn. Pure, so every order can be tested.

A Stop is never lost. Before the turn is sent, nothing is sent. Between the send and
turn/started, Codex answers an interrupt with "no active turn to interrupt" and runs the
turn to the end (measured), so the interrupt waits for turn/started.
"""

from collections.abc import Mapping

from claude_sessions.agents.codex.words import INTERRUPTED, LIMIT_WORDS
from claude_sessions.agents.events import TurnEnded


class CodexTurn:
    """One turn (see the module doc).

    Attributes:
        thread_id: The thread it runs in.
        turn_id: Codex's id for it, once known.
        is_interrupted: It was stopped.
        is_sent: Its request was written to Codex.
        is_started: turn/started arrived.
        is_compaction: It only compacts.
        is_compacted: A compaction was reported in it.
    """

    def __init__(self, thread_id: str, is_compaction: bool = False) -> None:
        self.thread_id = thread_id
        self.turn_id: str | None = None
        self.is_interrupted = False
        self.is_sent = False
        self.is_started = False
        self.is_compaction = is_compaction
        self.is_compacted = False
        self.failure: str | None = None
        self.final_text = ""

    def stop(self) -> bool:
        """Note a Stop; True when turn/interrupt can be sent now."""
        self.is_interrupted = True
        return self.is_started

    def on_reply(self, turn_id: object) -> None:
        """The id turn/start answered with."""
        if isinstance(turn_id, str) and self.turn_id is None:
            self.turn_id = turn_id

    def on_started(self, turn_id: object) -> bool:
        """turn/started arrived; True when a remembered Stop must be sent now."""
        if not isinstance(turn_id, str) or self.is_started:
            return False
        if self.turn_id is not None and turn_id != self.turn_id:
            return False
        self.turn_id, self.is_started = turn_id, True
        return self.is_interrupted

    def on_completed(self, turn: Mapping, reset_words: str, signed_out: str) -> TurnEnded:
        """The end turn/completed reports.

        Args:
            turn: The notification's turn.
            reset_words: When the usage limit resets, or "".
            signed_out: What to say when Codex is signed out.
        """
        status = turn.get("status")
        if self.failure is not None:
            return self.ended(self.failure)
        if self.is_interrupted or status == "interrupted":
            return self.ended(INTERRUPTED)
        if status == "completed":
            return self.ended(None)
        error = turn.get("error")
        error = error if isinstance(error, Mapping) else {}
        info = error.get("codexErrorInfo")
        if info == "unauthorized":
            return self.ended(signed_out)
        if info == "usageLimitExceeded":
            return self.ended(LIMIT_WORDS + reset_words)
        message = error.get("message")
        return self.ended(str(message) if message else "Codex reported an error.")

    def ended(self, error: str | None) -> TurnEnded:
        """The turn's end. No cost: a number would be added to Claude's."""
        text = "" if error else self.final_text
        return TurnEnded(self.thread_id, text, error is not None, error, None)
