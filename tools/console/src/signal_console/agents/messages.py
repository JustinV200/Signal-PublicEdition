"""The words the console sends main, and the matching line shown in the console.

Typed text becomes a plain-language request main carries out with its own
tools (buttons don't: the server runs them, see signal_console.actions).
Each starts with MARKER and the owner's name (SIGNAL_OWNER_NAME in .env, see
signal_console.owner), since the daemon's prompt shows no sender name. A message
from the phone door says so in its marker (`[Signal console, phone]`). The marker
is a label only, never proof of consent: any process holding the sessions
daemon's token can send the same words.
"""

from dataclasses import dataclass
from typing import Any

from signal_console.owner import read_owner_name
from signal_console.paths import ENV_FILE_PATH

MARKER = "[Signal console]"
# Where a message came from other than the PC's own page; it goes in the marker and the feed.
PHONE_VIA = "phone"
# A tool page's message carries `page:<tool id>` as its `via`, so the feed and the activity
# recorder can tell which page it came from.
PAGE_VIA_PREFIX = "page:"
MAX_TEXT_CHARS = 20_000


class RequestError(ValueError):
    """The text can't be sent (not a string, blank or too long)."""


@dataclass(frozen=True)
class ConsoleRequest:
    """One thing the owner asked for in the console.

    Attributes:
        display_text: The "you" line the console shows.
        orchestrator_text: What the sessions daemon sends main.
        via: PHONE_VIA for a message sent through the phone door, `page:<tool>` for a tool
            page's chat box, else None.
        agent: The agent it goes to; None means main.
        stop: True for Stop & send (interrupt the agent's turn), else it queues.
    """

    display_text: str
    orchestrator_text: str
    via: str | None = None
    agent: str | None = None
    stop: bool = False


def _check_text(text: Any) -> None:
    """Raise RequestError unless `text` is a non-blank string within MAX_TEXT_CHARS."""
    if not isinstance(text, str) or not text.strip():
        raise RequestError("text must be a non-empty string")
    if len(text) > MAX_TEXT_CHARS:
        raise RequestError(f"text is longer than {MAX_TEXT_CHARS} characters")


def chat_request(text: Any, via: str | None = None) -> ConsoleRequest:
    """A message the owner typed.

    Args:
        text: The typed text, from the request body (checked here).
        via: PHONE_VIA when it came through the phone door; None for the PC's page.

    Raises:
        RequestError: Not a string, blank, or longer than MAX_TEXT_CHARS.
        OSError: The repo's .env exists but can't be read (its first read only).
    """
    _check_text(text)
    marker = f"[Signal console, {via}]" if via else MARKER
    return ConsoleRequest(text, f"{marker} {read_owner_name(ENV_FILE_PATH)}: {text}", via)


def page_chat_request(text: Any, tool: str) -> ConsoleRequest:
    """A message the owner typed in a tool's page; main is told which page it came from.

    Args:
        text: The typed text, from the request body (checked here, as chat_request does).
        tool: The tool's id (`mail`, `analysis-chamber`), which main knows by that name.

    Raises:
        RequestError: Not a string, blank, or longer than MAX_TEXT_CHARS.
        OSError: The repo's .env exists but can't be read (its first read only).
    """
    _check_text(text)
    marker = f"[Signal console, from the {tool} page]"
    return ConsoleRequest(
        text, f"{marker} {read_owner_name(ENV_FILE_PATH)}: {text}", f"{PAGE_VIA_PREFIX}{tool}"
    )
