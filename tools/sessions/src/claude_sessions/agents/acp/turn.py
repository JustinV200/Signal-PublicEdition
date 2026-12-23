"""Turn: the state of one Signal turn with an ACP agent. Pure, so every order can be tested.

One Signal turn is one or more ACP prompts, sent one at a time. Only the reply to a prompt
can end the turn, and only on_reply decides whether it ends or gets one more prompt: a
refused call, a skipped question and a command past its time limit all make the agent reply
early (and a command goes on working unseen).
"""

from collections.abc import Mapping
from typing import NamedTuple

from claude_sessions.agents.events import TurnEnded
from claude_sessions.agents.jsonrpc import PeerClosed

MAX_EXTRA_PROMPTS = 3

REFUSED_PROMPT = "That call was refused. Carry on without it, or say what you need."
OVERRUN_PROMPT = (
    "That command ran past its time limit and was stopped. Run it again with a longer "
    "`timeout` (at most 600000), in smaller parts, or finish without it."
)
SKIPPED_PROMPT = "That question was skipped. Carry on without the answer, or say what you need."
INTERRUPTED = "Interrupted."
KEPT_REFUSING = "It kept asking for calls that were refused."
KEPT_ASKING = "It kept asking questions that were skipped."
KEPT_OVERRUNNING = "Its commands kept running past their time limit."
STOPPED_ITSELF = "The agent stopped by itself."
COMPACT_FAILED = "Compacting failed."
NOT_STOPPED = "It didn't stop when asked, so Signal closed it. Its conversation is kept."


class Next(NamedTuple):
    """What a reply leads to; exactly one field is set.

    Attributes:
        prompt: One more prompt to send in the same turn.
        ended: The turn's end.
    """

    prompt: str | None
    ended: TurnEnded | None


class Turn:
    """One Signal turn's state (see the module doc).

    Attributes:
        session_id: The ACP session the turn runs in.
        is_interrupted: The owner stopped it; set by the session.
        is_compaction: It only ends well once the agent said compacting worked.
    """

    def __init__(self, session_id: str, is_compaction: bool = False) -> None:
        """Start a turn; is_compaction for one that only ends well once compacting did."""
        self.session_id = session_id
        self.is_interrupted = False
        self.is_compaction = is_compaction
        self._is_compacted = False
        self._failure: str | None = None
        self._final_text = ""
        self._extra_prompts = 0
        # About the prompt that is out now; cleared by each reply.
        self._had_refusal = False
        self._why_refused = ""
        self._had_skip = False
        self._had_overrun = False

    @property
    def is_stopping(self) -> bool:
        """The owner or Signal has cancelled the turn: nothing more of it may be allowed."""
        return self.is_interrupted or self._failure is not None

    def note_refusal(self, why: str = "") -> None:
        """A call of this prompt was not allowed; why is for the model."""
        self._had_refusal = True
        self._why_refused = why or self._why_refused

    def note_skip(self) -> None:
        """A question of this prompt got no answer."""
        self._had_skip = True

    def note_overrun(self) -> None:
        """A command of this prompt ran past its time limit."""
        self._had_overrun = True

    def note_text(self, text: str) -> None:
        """A whole text block the agent wrote; the last one is the turn's reply."""
        self._final_text = text

    def note_compaction(self, status: str) -> None:
        """What the agent said about compacting ("completed" or "failed")."""
        self._is_compacted = status == "completed"

    def fail(self, reason: str) -> None:
        """Signal is stopping the turn itself; the reply then ends it with this reason."""
        self._failure = self._failure or reason

    def closed_unstopped(self) -> None:
        """The agent ignored a cancel and is being closed; that outranks any earlier reason."""
        self._failure = NOT_STOPPED

    def interrupted(self) -> TurnEnded:
        """The end of an interrupted turn that has no prompt out."""
        return self._ended(INTERRUPTED)

    def on_reply(self, reply: Mapping | PeerClosed) -> Next:
        """End the turn, or ask for one more prompt.

        Args:
            reply: The prompt's result, {"error": {"message": ...}} for an error reply,
                or PeerClosed when the agent is gone.

        Returns:
            The next step; the first rule that fits wins.
        """
        had_refusal, self._had_refusal = self._had_refusal, False
        had_skip, self._had_skip = self._had_skip, False
        had_overrun, self._had_overrun = self._had_overrun, False
        why, self._why_refused = self._why_refused, ""
        if isinstance(reply, PeerClosed):
            return self._end(self._failure or str(reply))
        if "error" in reply:
            return self._end(self._failure or _error_words(reply["error"]))
        if self.is_interrupted:
            return self._end(INTERRUPTED)
        if self._failure is not None:
            return self._end(self._failure)
        reason = reply.get("stopReason")
        if reason == "cancelled" and had_refusal:
            return self._again(f"{why} {REFUSED_PROMPT}".lstrip(), KEPT_REFUSING)
        if reason == "cancelled" and had_skip:
            return self._again(SKIPPED_PROMPT, KEPT_ASKING)
        if had_overrun:
            return self._again(OVERRUN_PROMPT, KEPT_OVERRUNNING)
        if reason == "end_turn":
            return self._finish()
        if reason == "cancelled":
            return self._end(STOPPED_ITSELF)
        return self._end(f"The agent stopped: {reason or 'no reason given'}.")

    def _again(self, prompt: str, gave_up: str) -> Next:
        """One more prompt, unless this turn has had its share."""
        if self._extra_prompts >= MAX_EXTRA_PROMPTS:
            return self._end(gave_up)
        self._extra_prompts += 1
        return Next(prompt, None)

    def _finish(self) -> Next:
        """The agent says it is done; a compaction also has to have worked."""
        if self.is_compaction and not self._is_compacted:
            return self._end(COMPACT_FAILED)
        return Next(None, self._ended(None))

    def _end(self, error: str) -> Next:
        return Next(None, self._ended(error))

    def _ended(self, error: str | None) -> TurnEnded:
        text = "" if error else self._final_text
        return TurnEnded(self.session_id, text, error is not None, error, None)


def _error_words(error: object) -> str:
    """An error reply's message, or a sentence when it has none."""
    message = error.get("message") if isinstance(error, Mapping) else None
    return message if isinstance(message, str) and message else "The agent reported an error."
