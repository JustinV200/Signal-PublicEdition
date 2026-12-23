"""The sentences the owner reads about Codex."""

import shlex
from pathlib import Path

NOT_SAVED_TEXT = "The earlier conversation wasn't saved, so this is a new one."
STILL_OPEN_WORDS = (
    "Another Codex process still has this conversation open. Stop it, then try again."
)
TOO_SLOW = "Codex didn't answer in time."
LIMIT_WORDS = "Codex's usage limit is reached."
INTERRUPTED = "Interrupted."
NOT_STOPPED = "It didn't stop when asked, so Signal closed it. Its conversation is kept."
WRITES_OUTSIDE = "It may write outside the project folder."
NOT_RUNNING = "Codex isn't running."
NOT_CLEANED = (
    "Signal couldn't confirm that its running command stopped, so it closed Codex. "
    "The conversation is kept."
)
MAY_STILL_RUN = "Signal couldn't stop or close Codex completely, so a command may still be running."
CLEARED_BEFORE_STOP = "The conversation was already cleared when the Stop arrived."


def signed_out_words(home: Path, *, in_settings: bool = False) -> str:
    """How to sign in: with Signal's home, since a plain `codex login` signs in the
    owner's own, which Signal never reads."""
    command = f"`CODEX_HOME={shlex.quote(str(home))} codex login`"
    if in_settings:
        return f"Not signed in. Run {command} in a terminal, then press Check again."
    return f"Codex is signed out. Run {command} in a terminal, then try again."


def unknown_model_words(model: str) -> str:
    """A model Codex doesn't list: it would only warn, and run with other tools."""
    return f"Codex doesn't offer {model}. Pick a model from the list."
