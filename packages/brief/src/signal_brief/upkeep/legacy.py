"""Inferred families for waits logged before families existed (used by cleanup only).

Two waits from one source whose titles match once dates and times are blanked are
taken as one recurring wait. Other numbers stay, so "Approve PR 12" and "Approve
PR 13" stay apart: the conservative rule. The family is a hash, so cleanup output
never prints title text.
"""

import hashlib
import re

from signal_brief.log import LEGACY_FAMILY_PREFIX, Entry

# A closed list, so "junior" or "market" isn't read as a month.
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
# In order: ISO date, numeric date (a slash, or a dashed 4-digit year; a bare "3-1" is a
# score or section), "Dec 3(rd), 2026", "3 Dec", clock time, weekday (a full name, or an
# abbreviation followed by a comma or a number, so "Mon Corp" stays a name).
_DATE_TIME_TOKENS = re.compile(
    "|".join(
        [
            r"\b\d{4}-\d{1,2}-\d{1,2}\b",
            r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b",
            r"\b\d{1,2}-\d{1,2}-\d{4}\b",
            rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?\b",
            rf"\b\d{{1,2}}\s+{_MONTH}\b",
            r"\b\d{1,2}:\d{2}(?:\s?[ap]m)?\b",
            r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            r"\b(?:mon|tues?|wed|thu|thurs?|fri|sat|sun)\b(?=,|\s+\d)",
        ]
    ),
    re.IGNORECASE,
)
_HASH_CHARS = 12


def normalize_title(title: str) -> str:
    """`title` lowercased, each date or time token replaced by <d>, spaces collapsed."""
    blanked = _DATE_TIME_TOKENS.sub("<d>", title.lower())
    return " ".join(blanked.split()).strip(" .,:;-")


def legacy_family(entry: Entry) -> str:
    """legacy:<source>:<hash of the normalized title>, for an entry with no family."""
    digest = hashlib.sha256(normalize_title(entry.content.title).encode()).hexdigest()
    return f"{LEGACY_FAMILY_PREFIX}{entry.content.source}:{digest[:_HASH_CHARS]}"
