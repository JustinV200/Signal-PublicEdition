"""What a run added or changed, in plain words, for the digest email.

Inbox lines lose their date and source tag and keep their account alias apart. A new
todo already shown in the lists above isn't said again; one that ended up hidden or
later is, so nothing new is ever invisible. Other files get one line each.
"""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath

from mail_digest.digest_email.words import Item, cut, label_for, parse_item, plain_day

MAX_MAIL_LINE_CHARS = 300
MAX_SENDER_CHARS = 60
# An inbox line: a bullet or checkbox (both optional), a date, `[alias]`, then the words.
INBOX_LINE = re.compile(
    r"(?:[-*+]\s+)?(?:\[[ xX]\]\s+)?(?:\d{4}-\d{2}-\d{2}\s+)?(?:\[(?P<alias>[^\]]+)\]\s+)?"
    r"(?P<text>.*?)(?:\s+\((?:mail|site)\))?\s*"
)
TICKED_TODO = re.compile(r"(\s*[-*+]\s+)\[[xX]\]")
OPEN_BOX = re.compile(r"\s*[-*+]\s+\[ \]\s")
# The bullet or number in front of a priority or note line.
LINE_MARK = re.compile(r"\s*(?:\d+[.)]|[-*+])\s+")

SENDER_SPLIT = ": "

Key = tuple[str, str, date | None, str]


@dataclass(frozen=True)
class InboxNote:
    """One new inbox line: the line as written (stripped), its words, its account alias and
    its sender (the words before the first ": "; "" without one, or when they are too long
    to be one, so nothing is cut)."""

    line: str
    text: str
    alias: str
    sender: str = ""


@dataclass(frozen=True)
class NewMail:
    """A run's new lines: each inbox line once, then the other lines in plain words.

    has_added: the run added any line at all, also one the lists above already show.
    """

    inbox: tuple[InboxNote, ...]
    other: tuple[str, ...]
    has_added: bool = False


def new_mail(
    new_lines: dict[str, list[str]],
    today: date,
    shown: set[Key],
    placeholders: set[tuple[str, str]],
) -> NewMail:
    """A run's new lines as the email says them.

    inbox: every new inbox line, in order. other: new todos and plan notes, then one line
    per other file. shown: the keys of the todos the lists print (a todo says again unless a
    printed one has its tag, name and due day and all its words). placeholders: the tag and
    name of the week template's own todos, which are never said.
    """
    inbox: list[InboxNote] = []
    todos: list[str] = []
    files: list[str] = []
    for path, added in new_lines.items():
        name = PurePosixPath(path).name
        if name == "inbox.md":
            inbox += [note for text in added if (note := _inbox_note(text))]
        elif name == "plan.md":
            todos += _plan_lines(added, today, shown, placeholders)
        elif added:
            count = f"{len(added)} line{'s' if len(added) != 1 else ''}"
            files.append(f"Updated: {_file_words(PurePosixPath(path))} ({count})")
    return NewMail(tuple(inbox), (*todos, *files), any(new_lines.values()))


def _inbox_note(text: str) -> InboxNote | None:
    """One inbox line as `Sender: what matters` plus its alias, or None if it says nothing."""
    match = INBOX_LINE.fullmatch(text.strip())
    body = " ".join((match["text"] if match else text).split())
    if not body:
        return None
    alias = (match["alias"] if match and match["alias"] else "").strip()
    sender, _, rest = body.partition(SENDER_SPLIT)
    sender = sender if rest and len(sender) <= MAX_SENDER_CHARS else ""
    return InboxNote(text.strip(), cut(body, MAX_MAIL_LINE_CHARS), alias, sender)


def _plan_lines(
    added: list[str], today: date, shown: set[Key], placeholders: set[tuple[str, str]]
) -> list[str]:
    """What a plan's new lines say that the lists above don't.

    New open todos not printed above, new ticked ones ("Done: ..."), and any other new
    line (a priority, a note, an indented note) as "Plan: ...", except a priority that
    names a todo printed above. Headings and blank lines are left out.
    """
    lines = []
    for text in added:
        if not text.strip() or text.lstrip().startswith("#"):
            continue
        is_done = bool(TICKED_TODO.match(text))
        is_todo = is_done or bool(OPEN_BOX.match(text))
        plain = (
            TICKED_TODO.sub(r"\1[ ]", text) if is_todo else f"- [ ] {LINE_MARK.sub('', text, 1)}"
        )
        item = parse_item(plain, today)
        if item is None or item.base in placeholders:
            continue
        if not is_done and _adds_nothing(item, shown, is_todo):
            continue
        kind = "Done" if is_done else _new_todo(item, today) if is_todo else "Plan"
        lines.append(f"{kind}: {item.text}")
    return lines


def _adds_nothing(item: Item, shown: set[Key], is_todo: bool) -> bool:
    """True if a printed todo (same tag and name, and due day for a todo) says it all."""
    size = 3 if is_todo else 2
    words = item.task.casefold()
    return any(key[:size] == item.key[:size] and words in key[3] for key in shown)


def _new_todo(item: Item, today: date) -> str:
    """ "New to-do", with when it's due if it says."""
    if item.due is None:
        return "New to-do"
    day = item.due.date()
    return f"New to-do, {'due' if day >= today else 'was due'} {plain_day(day, today)}"


def _file_words(path: PurePosixPath) -> str:
    """ "hist-205/README.md" -> "HIST 205 notes"; another file -> its name in words."""
    if path.stem.casefold() == "readme":
        return f"{label_for(path.parent.name) or 'Life'} notes"
    return label_for(path.stem)
