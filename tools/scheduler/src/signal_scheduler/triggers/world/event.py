"""Event: what an outside trigger hands on when it fires, kept safe for each reader.

An event has two parts. `title` is Signal's own words plus a short sanitised piece of the
outside text ("New mail from Bob Smith"): the only outside text a notification may carry
(spec 7.18 Safety). `payload` is the outside data itself (the mail, the text, the page) as
JSON text. It reaches main or an agent only through the action runners, which put it in
the `<untrusted_event_payload>` frame (actions/untrusted.py).
"""

import json
import unicodedata
from dataclasses import dataclass

MAX_TITLE_PART_CHARS = 40
ELLIPSIS = "..."
# Plain punctuation kept in a title; everything else (brackets, slashes, quotes, tags,
# markup) becomes a space, so a title can't pass for a frame, a tag or a marker.
TITLE_PUNCTUATION = set(" .,'&()-_@!?+#:")


@dataclass(frozen=True)
class Event:
    """One fired outside event.

    Attributes:
        title: Signal's words plus a sanitised outside part, safe for a notification.
        payload: The outside data as JSON text; only ever handed on framed.
    """

    title: str
    payload: str


def make_event(words: str, outside: object, data: dict) -> Event:
    """An event titled `words` plus the sanitised `outside`, carrying `data`.

    Args:
        words: Signal's own words ("New mail from").
        outside: Outside text for the title (a sender, a page's host), or "".
        data: The outside data, JSON-serialisable.
    """
    part = sanitize_title_part(outside)
    title = f"{words} {part}" if part else words
    return Event(title, json.dumps(data, ensure_ascii=True))


def sanitize_title_part(outside: object) -> str:
    """Outside text cut down to a short, plain, one-line title part.

    Letters, digits, spaces and plain punctuation only (NFKC first, so look-alike forms
    fold), at most MAX_TITLE_PART_CHARS.
    """
    text = unicodedata.normalize("NFKC", str(outside or ""))
    kept = "".join(
        char if char in TITLE_PUNCTUATION or unicodedata.category(char)[0] in "LN" else " "
        for char in text
    )
    flat = " ".join(kept.split())
    if len(flat) <= MAX_TITLE_PART_CHARS:
        return flat
    return flat[: MAX_TITLE_PART_CHARS - len(ELLIPSIS)].rstrip() + ELLIPSIS
