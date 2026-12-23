"""The 48-hour rule: does a wait's text name a time that is near, past, or can't be read?

Triage never touches a wait with a deadline cue, so this over-protects on purpose: relative
words ("tomorrow"), any weekday, any clock time, and any date within the window or already
past all count, and so does a date that can't exist. Only a plainly distant date, or no cue
at all, leaves a wait free.
"""

import re
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta

DEADLINE_WINDOW = timedelta(hours=48)

# The same closed month list as upkeep/legacy.py (so "junior" isn't read as a month).
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_MONTH_NAMES = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

_RELATIVE = re.compile(
    r"\b(?:today|tonight|tomorrow|tmrw|tmr|eod|eow|asap|overdue|now"
    r"|this (?:morning|afternoon|evening|week)|end of (?:the )?(?:day|week)"
    r"|in \d+\s*(?:hours|hour|hrs|hr|h|minutes|minute|mins|min))\b"
)
_WEEKDAY = re.compile(
    r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday"
    r"|mon|tues?|wed|thu|thurs?|fri|sat|sun)\b"
)
_CLOCK = re.compile(r"\b\d{1,2}(?::\d{2})?\s?(?:am|pm)\b|\b\d{1,2}:\d{2}\b")

# Each pattern names its parts: y (year, optional), m (a number or a month name), d (day).
_DATE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\b(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\b",  # ISO
        r"\b(?P<m>\d{1,2})/(?P<d>\d{1,2})(?:/(?P<y>\d{2,4}))?\b",  # 12/15, 12/15/26
        r"\b(?P<m>\d{1,2})-(?P<d>\d{1,2})-(?P<y>\d{4})\b",  # 12-15-2026
        # a bare 12-15; a score like 3-1 also matches, which only over-protects.
        r"(?<![\d-])(?P<m>\d{1,2})-(?P<d>\d{1,2})(?![\d-])",
        rf"\b(?P<m>{_MONTH})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<y>\d{{4}}))?\b",
        rf"\b(?P<d>\d{{1,2}})\s+(?P<m>{_MONTH})(?:\s+(?P<y>\d{{4}}))?\b",
    )
)


def deadline_within(text: str, now: datetime, window: timedelta = DEADLINE_WINDOW) -> bool:
    """Whether `text` names a time that is less than `window` away, or already past, or can't be
    read. Conservative: when in doubt, True (the wait is protected)."""
    lowered = text.casefold()
    if any(p.search(lowered) for p in (_RELATIVE, _WEEKDAY, _CLOCK)):
        return True
    for found in _dates(lowered, now):
        # A past date is negative here, so an overdue deadline counts as near.
        if found is None or datetime.combine(found, time(23, 59), now.tzinfo) - now < window:
            return True
    return False


def _dates(text: str, now: datetime) -> Iterator[date | None]:
    """Every date the text names; None for one that can't exist (2/30, month 13)."""
    for pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            yield _to_date(match, now.date())


def _to_date(match: re.Match[str], today: date) -> date | None:
    parts = match.groupdict()
    month_text = parts["m"].rstrip(".")
    month = int(month_text) if month_text.isdigit() else _MONTH_NAMES.index(month_text[:3]) + 1
    day, year = int(parts["d"]), parts.get("y")
    if year:
        return _safe_date(int(year) + (2000 if len(year) == 2 else 0), month, day)
    # No year: the nearest of last, this and next year, so "Jan 2" in December means next month.
    candidates = [_safe_date(today.year + shift, month, day) for shift in (-1, 0, 1)]
    valid = [c for c in candidates if c is not None]
    return min(valid, key=lambda c: abs((c - today).days)) if valid else None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
