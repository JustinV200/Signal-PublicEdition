"""Matches the model's explanations to the inbox lines this run really added.

The model wrote each explanation after reading untrusted email, so an item is kept only if
its `line` is exactly a new inbox line from this run (after the KB guard) and its title and
meaning pass the guard's own line rules (kb.is_safe_text: no links, markup or long numbers)
and the speech rule (claude's is_safe_to_speak: no "@", bare domain or long number, even one
split by spaces). An item that says it comes from Signal ("Signal" as the sender or subject
of a security, sign-in or account message) is dropped as well, since the mail may be a
fake. Anything dropped leaves that inbox line in plain words. An inbox line is explained at
most once, and an item is used at most once; for two items on one line, the one that needs
the owner wins.
"""

import re
from collections.abc import Sequence

from mail_digest.claude import Explanation, is_safe_to_speak
from mail_digest.digest_email.mail import InboxNote
from mail_digest.kb import is_safe_text

SIGNAL = re.compile(r"\bsignal\b", re.IGNORECASE)


def match_explanations(
    notes: Sequence[InboxNote], items: Sequence[Explanation]
) -> dict[int, Explanation]:
    """The explanation of each new inbox line that has a valid one, by its index in notes."""
    by_line: dict[str, Explanation] = {}
    for item in items:
        if not _is_safe(item):
            continue
        first = by_line.get(item.line.strip())
        if first is None or (item.needs_you and not first.needs_you):
            by_line[item.line.strip()] = item  # the first of a line, unless a later one needs you
    matched = {}
    for index, note in enumerate(notes):
        item = by_line.pop(note.line, None)
        if item is not None:
            matched[index] = item
    return matched


def _is_safe(item: Explanation) -> bool:
    """True if the title is non-empty and the title and meaning are safe in a KB line and aloud.

    An explanation that names Signal is not: the model may be repeating a fake account mail.
    """
    texts = (item.title, item.meaning)
    if any(SIGNAL.search(text) for text in (item.line, *texts)):
        return False
    if not item.title.strip():
        return False
    return all(
        (not text.strip() or is_safe_text(text)) and is_safe_to_speak(text) for text in texts
    )
