"""Turns one plan todo line into the words the digest email shows.

A line like `- [ ] [chem-120] Reading quiz (due 2026-12-24 23:59; 90 min; carried from
12-14) (mail)` becomes an Item: its label ("CHEM 120"), task, due time and flags. The
words are the line as written with only the checkbox, tag, source tag, a due part that
parsed and the carried part taken out, so any other note survives; a due marker that
doesn't parse (`25:00`, `11:59 PM`) stays as text. The tag, name and due markers come
from mail_digest.deadlines' pattern (a due day ends in `)`, `;` or `,`). Dates are built
by hand (no %-d on Windows, no locale).
"""

import re
from dataclasses import dataclass
from datetime import date, datetime

from mail_digest.deadlines import END_OF_DAY, open_todos
from mail_digest.rollover import carried_since

# Inside one innermost parenthetical: `due 2026-12-24 23:59` or `was due 2026-12-24`, ending
# at `;`, `,` or the end, as deadlines' DUE_MARKER requires.
DUE_HEAD = re.compile(
    r"(?:was )?due (?P<day>\d{4}-\d{2}-\d{2})(?: (?P<clock>\d{1,2}:\d{2}))?(?=[;,]|$)"
)
PAREN = re.compile(r"\((?P<inner>[^()]*)\)")
CARRIED_PIECE = re.compile(r"(?:^|[;,])\s*carried(?: from \d{2}-\d{2})?\s*(?=[;,]|$)")
CHECKBOX = re.compile(r"\s*[-*+]\s+\[ \]\s+")
LEADING_TAG = re.compile(r"\[[A-Za-z0-9-]+\]\s*")
SOURCE_TAG = re.compile(r"\s*\((?:mail|site)\)\s*$")
ANY_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
LETTERS_DIGITS = re.compile(r"[A-Za-z]+-\d+")
TODO_VERIFY = re.compile(r"TODO: verify(?: submitted)?", re.IGNORECASE)
MAX_ITEM_CHARS = 140
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
FULL_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
FULL_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip


@dataclass(frozen=True)
class Item:
    """One open todo as the email words it.

    label: the course or area ("CHEM 120", "" if untagged). name: its name for matching.
    task: what the email says of it (see the module docstring). due: its latest due (or
    was-due) time, None without a readable marker. has_time: that marker gave a clock
    time. carried: the day of its `carried from` mark, None without one. live: its text
    holds a real date today or later. in_overdue: it sits under `## Overdue`. source:
    which plan it came from ("this" or "next").
    """

    label: str
    name: str
    task: str
    due: datetime | None
    has_time: bool
    carried: date | None
    live: bool = False
    in_overdue: bool = False
    source: str = ""

    @property
    def base(self) -> tuple[str, str]:
        """Its tag and name, which is how the week template's placeholders match."""
        return self.label.casefold(), self.name.casefold()

    @property
    def key(self) -> tuple[str, str, date | None, str]:
        """What makes two lines the same todo: tag, name, due day and the words said.

        Two todos that differ only in a bracketed note are two items: the second is never
        lost. A near duplicate showing twice is fine.
        """
        return (*self.base, self.due.date() if self.due else None, self.task.casefold())

    @property
    def text(self) -> str:
        """`Label, task`, cut at MAX_ITEM_CHARS."""
        return cut(f"{self.label}, {self.task}" if self.label else self.task, MAX_ITEM_CHARS)


def parse_item(line: str, today: date, below: str = "") -> Item | None:
    """The Item for an open todo line, or None if it isn't one.

    below: the todo's indented lines, which can hold a real date that keeps it live.
    """
    todos = open_todos(line)
    if len(todos) != 1:
        return None
    tag, name = todos[0].tag, todos[0].name
    raw = SOURCE_TAG.sub("", CHECKBOX.sub("", line, count=1)).strip()
    raw = LEADING_TAG.sub("", raw, count=1) if tag else raw
    due, has_time = _pick_due(raw, today)
    task = _check_this(" ".join(PAREN.sub(_paren_words, raw).split())) or raw
    return Item(
        label=label_for(tag),
        name=name or task,
        task=task,
        due=due,
        has_time=has_time,
        carried=carried_since(line, today),
        live=any(day >= today for day in _days(f"{line}\n{below}")),
    )


def label_for(tag: str) -> str:
    """ "chem-120" -> "CHEM 120", "garden-club" -> "Garden Club", "" -> ""."""
    if LETTERS_DIGITS.fullmatch(tag):
        return tag.replace("-", " ").upper()
    return tag.replace("-", " ").title()


def cut(text: str, limit: int) -> str:
    """text, or its first words with "..." if it's longer than limit characters."""
    if len(text) <= limit:
        return text
    head = text[: limit - 3]
    return (head.rsplit(" ", 1)[0] if " " in head else head).rstrip(" ,;:") + "..."


def day_words(day: date, today: date) -> str:
    """ "Today", "Tomorrow", else plain_day."""
    if day == today:
        return "Today"
    if (day - today).days == 1:
        return "Tomorrow"
    return plain_day(day, today)


def plain_day(day: date, today: date) -> str:
    """ "Wed Dec 23", with the year added when it isn't today's year."""
    words = f"{DAYS[day.weekday()]} {MONTHS[day.month - 1]} {day.day}"
    return words if day.year == today.year else f"{words} {day.year}"


def full_day(day: date) -> str:
    """ "Wednesday, December 23" (the email's title)."""
    return f"{FULL_DAYS[day.weekday()]}, {FULL_MONTHS[day.month - 1]} {day.day}"


def comma_day(day: date, today: date) -> str:
    """ "Thu, Dec 17", with ", 2025" added when it isn't today's year."""
    words = f"{DAYS[day.weekday()]}, {MONTHS[day.month - 1]} {day.day}"
    return words if day.year == today.year else f"{words}, {day.year}"


def due_words(item: Item, today: date) -> str:
    """When a dated todo is due: "today at 8:00 AM", "tomorrow", "Sat, Dec 26 at 12:00 PM"."""
    when = day_words(item.due.date(), today)
    if when not in ("Today", "Tomorrow"):
        when = comma_day(item.due.date(), today)
    when = when.lower() if when in ("Today", "Tomorrow") else when
    return f"{when} at {clock_words(item.due)}" if item.has_time else when


def clock_words(moment: datetime) -> str:
    """12-hour time: "3:30 PM", "12:00 AM"."""
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'AM' if moment.hour < 12 else 'PM'}"


def _moment(head: re.Match[str]) -> tuple[datetime, bool] | None:
    """(time, whether it had a clock) of a DUE_HEAD match, None if it isn't a real time."""
    try:
        day = date.fromisoformat(head["day"])
        clock = datetime.strptime(head["clock"], "%H:%M").time() if head["clock"] else None
    except ValueError:
        return None
    return datetime.combine(day, clock or END_OF_DAY), clock is not None


def _pick_due(raw: str, today: date) -> tuple[datetime | None, bool]:
    """(the readable due or was-due time to use, whether it had a clock), else (None, False).

    With several, the earliest that is today or later, else the latest.
    """
    found = []
    for paren in PAREN.finditer(raw):
        head = DUE_HEAD.match(paren["inner"])
        moment = _moment(head) if head else None
        if moment:
            found.append(moment)
    coming = [moment for moment in found if moment[0].date() >= today]
    pick = min(coming) if coming else max(found, default=None)
    return pick or (None, False)


def _days(text: str) -> list[date]:
    """Every real YYYY-MM-DD date in text."""
    days = []
    for found in ANY_DAY.findall(text):
        try:
            days.append(date.fromisoformat(found))
        except ValueError:
            continue
    return days


def _paren_words(paren: re.Match[str]) -> str:
    """A parenthetical without its readable due part and carried part, or as written."""
    inner = paren["inner"]
    head = DUE_HEAD.match(inner)
    rest = inner[head.end() :] if head and _moment(head) else inner
    cleaned = CARRIED_PIECE.sub("", rest).strip(" ;,")
    if cleaned == inner.strip(" ;,") and rest is inner:
        return paren[0]
    return f"({cleaned})" if cleaned else ""


def _check_this(text: str) -> str:
    """text with "TODO: verify" (or "... submitted") said as "check this"."""
    return TODO_VERIFY.sub("check this", text)
