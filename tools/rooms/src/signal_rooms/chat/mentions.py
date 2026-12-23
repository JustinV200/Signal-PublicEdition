"""@mentions: find them in a message and tell whether one is for us (locally only).

Part of chat/. A token is `@` plus up to 64 word, dot or dash characters, not glued to a word
(so `a@b.com` isn't one). Nothing is resolved across members: only "does it mention me".
"""

import re

from signal_rooms.chat.labels import fingerprint_groups
from signal_rooms.chat.text import drop_joiners

MAX_MENTIONS = 32
_TOKEN = re.compile(r"(?<![\w@])@([\w.-]{1,64})")


def find_mentions(text: str) -> tuple[str, ...]:
    """The @names in `text`, trailing dots and dashes dropped, deduped by case, at most 32.

    Joiners are dropped first, so the match agrees with what people see.
    """
    seen: dict[str, str] = {}
    for match in _TOKEN.finditer(drop_joiners(text)):
        name = match.group(1).rstrip(".-")
        if name:
            seen.setdefault(name.casefold(), name)
    return tuple(seen.values())[:MAX_MENTIONS]


def own_labels(display_name: str | None, own_key: str) -> frozenset[str]:
    """The casefolded names that mean us: our name (whole and first word) and fingerprint groups."""
    groups = fingerprint_groups(own_key)
    labels = {groups[0], "-".join(groups[:2])}
    if display_name:
        labels.add("".join(display_name.split()))
        labels.add(display_name.split()[0])
    return frozenset(label.casefold() for label in labels if label)


def mentions_me(mentions: tuple[str, ...], labels: frozenset[str]) -> bool:
    """True when any mention is one of our labels."""
    return any(mention.casefold() in labels for mention in mentions)
