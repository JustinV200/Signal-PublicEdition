"""What can go wrong with a managed session, in words: SessionError, a model that can't be
launched, and an agent's own exit.

The daemon's server turns a SessionError into an error reply; the message is written for
the caller (often a model), so it says what to do instead.
"""

from claude_sessions.daemon.session.record import SessionRecord, SessionState
from claude_sessions.models import ModelRefused, Source, cap_for_launch, parse_ref, source_of

# What a session's error says when its agent process ends by itself, by the model's source.
_EXITED_WORDS = {
    Source.CLAUDE: "the Claude CLI exited unexpectedly",
    Source.CODEX: "the Codex CLI exited unexpectedly",
    Source.LOCAL: "the local agent exited unexpectedly",
}


CLOSING_WORDS = "Signal's agent service is stopping, so nothing new can start."


class SessionError(ValueError):
    """The requested session operation isn't possible in the session's current state."""


def refuse_unlaunchable(adapter: object, model: str | None) -> None:
    """Ask before changing or stopping anything whether a launch on `model` would be refused.

    Args:
        adapter: What would open it; the router also says whether the source is installed.
        model: The stored model string.

    Raises:
        SessionError: The rules refuse it, or nothing installed runs it.
    """
    try:
        cap_for_launch(model)
        adapter_of(adapter, model)
    except ModelRefused as error:
        raise SessionError(str(error)) from error


def adapter_of(adapter: object, model: str | None) -> object:
    """The adapter that runs model's source: a router's pick, else `adapter` itself.

    Raises:
        ModelRefused: Nothing installed runs it, or it isn't a usable name.
    """
    adapter_for = getattr(adapter, "adapter_for", None)
    return adapter if adapter_for is None else adapter_for(parse_ref(model))


def agent_exited_words(model: str | None) -> str:
    """The error for the agent of this stored model exiting by itself."""
    return _EXITED_WORDS[source_of(model)]


# What the owner reads about a job saved before its first turn (record.first_prompts).
NOT_BEGUN_WORDS = "It hasn't begun its first message yet, so wait or send it one."
_SAVED_WORDS = "Its first message is saved: press Restart to send it."
_MAYBE_SENT_WORDS = (
    "It may already have got its first message, so Signal won't send it again by itself. "
    "To send it again, copy it into a message to this manager. To leave it, stop or close the "
    "manager. Anything you send starts a new conversation. The message:\n"
)


def maybe_sent_words(record: SessionRecord) -> str:
    """Why nothing is sent by itself, with the whole text."""
    return _MAYBE_SENT_WORDS + "\n\n".join(record.first_prompts)


def shown_error(record: SessionRecord) -> str | None:
    """The record's error, and what became of a saved job. Built when shown, so the job's text
    isn't kept in the error or sent in events."""
    if not record.first_prompts or record.state is not SessionState.ERROR:
        return record.error
    saved = maybe_sent_words(record) if record.is_sending_first else _SAVED_WORDS
    return " ".join(filter(None, (f"{record.error.rstrip('.')}." if record.error else "", saved)))
