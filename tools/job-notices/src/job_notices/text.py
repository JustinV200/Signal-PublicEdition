"""Cleans text that came from web pages, emails or a model before it goes in an email."""

import re
import unicodedata

_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_TAG = re.compile(r"</?untrusted_email_content>")
LINK_NOTE = "[link: open the original email]"
MAX_LINE = 400


def one_line(text: object, limit: int = MAX_LINE) -> str:
    """Text as one line: no control or format characters, cut to `limit`."""
    flat = " ".join(_plain(str(text or "")).split())
    return flat if len(flat) <= limit else flat[: limit - 3].rstrip() + "..."


def no_links(text: object, limit: int = MAX_LINE) -> str:
    """one_line with every URL replaced, so an email's link can't be passed on as ours."""
    return one_line(_URL.sub(LINK_NOTE, str(text or "")), limit)


def unwrap(text: object) -> str:
    """The mail tool's text without its <untrusted_email_content> tags."""
    return _TAG.sub("", str(text or ""))


def _plain(text: str) -> str:
    # Cc is control characters (send-self refuses them), Cf hidden ones.
    return "".join(
        " " if char in "\r\n\t" else char
        for char in text
        if char in "\r\n\t" or unicodedata.category(char) not in {"Cc", "Cf"}
    )
