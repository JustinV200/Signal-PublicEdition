"""The confirm window's words for owner_start, and the texts it can't show in full.

The window cuts the middle out of anything over its limit and turns hidden
characters into spaces, so both are refused rather than showing something other
than what is sent. Every line of Signal's is above the prompt and nothing follows
it, because a long prompt line wraps and could otherwise pose as one of Signal's.
"""

import re
import unicodedata
from typing import Any

from signal_confirm import sanitize_text

from claude_sessions.daemon.session import SessionError

# signal_confirm.dialog.MAX_MESSAGE_CHARS; a test keeps them equal.
MAX_DIALOG_CHARS = 2000
# A longer name or model would wrap, and could pose as a line of Signal's.
MAX_FIELD_CHARS = 60
TITLE = "Signal: start a manager"
_ALLOWED_CONTROLS = ("\n", "\t")
# Characters that show as nothing though their Unicode category doesn't say so.
# U+FE0F (emoji) stays allowed.
_BLANK_CHARS = frozenset(
    chr(point)
    for first, last in (
        (0x034F, 0x034F),
        (0x115F, 0x1160),
        (0x17B4, 0x17B5),
        (0x180B, 0x180F),
        (0x2800, 0x2800),
        (0x3164, 0x3164),
        (0xFFA0, 0xFFA0),
        (0xFE00, 0xFE0E),
        (0xE0100, 0xE01EF),
    )
    for point in range(first, last + 1)
)
_HIDDEN = (
    "The text has hidden characters, so the window couldn't show exactly what would be sent. "
    "Retype that part."
)
# An @ that starts a word, which Claude Code expands into that file's contents. One inside a
# word (an email address) isn't.
_ATTACHES = re.compile(r"(?<![A-Za-z0-9._-])@(?=\S)")
_ATTACHMENT = (
    "The text has an @ at the start of a word, which attaches a file the window can't show. "
    "Write it without the @."
)
_LONG_FIELD = f"The name or model is too long. Use at most {MAX_FIELD_CHARS} characters."


def normalise(prompt: str) -> str:
    """The prompt with \\n line ends; this is what is shown and what is sent."""
    return prompt.replace("\r\n", "\n").replace("\r", "\n")


def owner_start_text(args: dict[str, Any]) -> str:
    """The window's whole message.

    Args:
        args: repo, the normalised prompt, kind, and optionally name and model.

    Returns:
        Signal's lines, then the prompt.

    Raises:
        SessionError: The prompt has hidden characters or would attach a file, the name
            or model is too long, or the whole message doesn't fit the window.
    """
    prompt, name, model = args["prompt"], args.get("name"), args.get("model")
    if any(_is_hidden(char) for char in prompt):
        raise SessionError(_HIDDEN)
    if _ATTACHES.search(prompt):
        raise SessionError(_ATTACHMENT)
    if len(name or "") > MAX_FIELD_CHARS or len(model or "") > MAX_FIELD_CHARS:
        raise SessionError(_LONG_FIELD)
    message = "\n".join(
        [
            "Start this manager without the room mark, so it may use desktop control?",
            "Allow only if these are your own words. Signal can't tell if text was copied "
            "from a room.",
            "Deny, or no answer in 5 minutes, starts nothing.",
            f"Repo: {_one_line(args['repo'])}",
            f'Name: "{_one_line(name)}"' if name else "Name: none",
            f"Kind: {args['kind']}",
            f'Model: "{_one_line(model)}"' if model else "Model: default",
            "Everything below is the message it gets (scroll to read all of it):",
            prompt,
        ]
    )
    if len(message) > MAX_DIALOG_CHARS:
        raise SessionError(
            "That's too long to show in full in the confirm window. Shorten it by about "
            f"{len(message) - MAX_DIALOG_CHARS} characters."
        )
    return message


def _one_line(value: str) -> str:
    return sanitize_text(value, MAX_DIALOG_CHARS)


def _is_hidden(char: str) -> bool:
    if char in _ALLOWED_CONTROLS:
        return False
    category = unicodedata.category(char)
    return category.startswith("C") or category in ("Zl", "Zp") or char in _BLANK_CHARS
