"""Turns what the digest found into the email's sections and summary sentences.

build.py sorts the plan's todos and the run's new lines; this file words them: the explained
mail items, the todo lists and the news story become `layout.Section`s, and code (never a
model) writes the summary. A todo or inbox line is said exactly once, and every rule on what
is shown, hidden or counted stays in build.py's `sort_items`.
"""

import re
from dataclasses import dataclass
from datetime import date

from mail_digest.claude import Explanation
from mail_digest.digest_email.mail import SENDER_SPLIT, InboxNote, NewMail
from mail_digest.digest_email.news import NewsStory
from mail_digest.digest_email.render import Entry, Section
from mail_digest.digest_email.words import Item, comma_day, cut, due_words
from mail_digest.settings import MAX_TITLE_CHARS

MAX_UNDATED = 10
MAX_ITEM_CHARS = 140
MAX_ALIAS_CHARS = 40
NOT_WORD = re.compile(r"[\W_]+")
DAYS_AHEAD = 7


@dataclass(frozen=True)
class MailItems:
    """The run's inbox lines as entries: those that look like they need the owner, and the rest.

    needs_count: how many are explained as needing the owner. total: every new inbox line.
    has_added: the run added any line at all, to any file.
    """

    needs: tuple[Entry, ...]
    good: tuple[Entry, ...]
    needs_count: int
    total: int
    has_added: bool


def mail_items(mail: NewMail, matched: dict[int, Explanation]) -> MailItems:
    """Each new inbox line once: its own words always, with the model's title and meaning."""
    needs, good = [], []
    for index, note in enumerate(mail.inbox):
        item = matched.get(index)
        if item is None:
            good.append(_unexplained(note))
        elif item.needs_you:
            needs.append(_explained(note, item))
        else:
            good.append(_explained(note, item))
    return MailItems(tuple(needs), tuple(good), len(needs), len(mail.inbox), mail.has_added)


def line_words(note: InboxNote) -> str:
    """The line's own words without its sender ("Landlord: "), first letter up, ending in a stop."""
    words = note.text.removeprefix(note.sender + SENDER_SPLIT) if note.sender else note.text
    words = words[:1].upper() + words[1:]
    return words if words.endswith((".", "!", "?")) else f"{words}."


def _explained(note: InboxNote, item: Explanation) -> Entry:
    """The model's title, the line's own words, the meaning, and who it's from."""
    words, meaning = line_words(note), item.meaning
    return Entry(
        cut(item.title, MAX_TITLE_CHARS),
        words,
        "" if _repeats(meaning, words) else meaning,
        tuple(found for found in (_from_words(note),) if found),
    )


def _repeats(meaning: str, words: str) -> bool:
    """True if the meaning is empty or says nothing the line doesn't."""
    plain = [" ".join(NOT_WORD.sub(" ", text).casefold().split()) for text in (meaning, words)]
    return plain[0] in plain[1]


def _from_words(note: InboxNote) -> str:
    """ "From Landlord, to your alt account", "From Landlord", "From your alt account" or ""."""
    account = f"your {cut(note.alias, MAX_ALIAS_CHARS)} account" if note.alias else ""
    if note.sender:
        return f"From {note.sender}, to {account}" if account else f"From {note.sender}"
    return f"From {account}" if account else ""


def _unexplained(note: InboxNote) -> Entry:
    """An inbox line without an explanation: the sender as the title and the words under it."""
    meta = (f"From your {cut(note.alias, MAX_ALIAS_CHARS)} account",) if note.alias else ()
    if note.sender:
        return Entry(note.sender, line_words(note), meta=meta)
    return Entry(note.text, meta=meta)


def needs_section(found: MailItems) -> Section | None:
    """The "Needs you" section, only when some line looks like it needs the owner."""
    return Section("Needs you", found.needs) if found.needs else None


def overdue_section(overdue: list[Item], undated: list[Item], today: date) -> Section | None:
    """The "Overdue" section (dated ones, newest first, then those with no date), or None."""
    entries = [_todo(item, f"Was due {comma_day(item.due.date(), today)}") for item in overdue]
    entries += [_todo(item, "No due date") for item in undated]
    return Section("Overdue", tuple(entries)) if entries else None


def coming_up_section(soon: list[Item], later: int, today: date) -> Section:
    """The "Coming up" section: due today to 7 days ahead, then how many are later."""
    entries = tuple(_todo(item, f"Due {due_words(item, today)}") for item in soon)
    note = f"{later} more due later." if later else ""
    return Section("Coming up", entries, note=note, empty="Nothing due in the next 7 days.")


def _todo(item: Item, when: str) -> Entry:
    """A todo: its words as the title, when under it, its course or area as a small note."""
    meta = (f"For {item.label}",) if item.label else ()
    return Entry(cut(item.task, MAX_ITEM_CHARS), when, meta=meta)


def good_section(found: MailItems, other: tuple[str, ...]) -> Section | None:
    """ "Good to know": the other mail items, then new to-dos, plan notes and updated files."""
    if not (found.good or other):
        return None
    return Section("Good to know", found.good, bullets=other)


def no_date_section(undated: list[Item]) -> Section | None:
    """ "No date": at most MAX_UNDATED undated todos as a list, then how many more."""
    if not undated:
        return None
    extra = len(undated) - MAX_UNDATED
    bullets = tuple(item.text for item in undated[:MAX_UNDATED])
    return Section("No date", bullets=bullets, note=f"and {extra} more" if extra > 0 else "")


def news_section(story: NewsStory | None) -> Section | None:
    """ "Top news story": the title (linked), its description and the source's name."""
    if story is None:
        return None
    source = (story.source,) if story.source else ()
    entry = Entry(story.title, story.description, meta=source, link=story.link)
    return Section("Top news story", (entry,))


def summary(overdue: int, soon: int, found: MailItems, source: str) -> str:
    """One or two sentences: what's due, how many mail updates, how many look like they need you.

    overdue and soon count the overdue todos and those due within 7 days. It never says nobody
    needs the owner (the model could be wrong), and "no new updates" only when the run added
    nothing at all; a run that only added to-dos or notes gets no mail sentence.
    """
    return f"{_due_sentence(overdue, soon)} {_mail_sentence(found, source)}".strip()


def _due_sentence(overdue: int, soon: int) -> str:
    """What's overdue and what's due in the next week, as one sentence."""
    ahead = f"due in the next {DAYS_AHEAD} days"
    if overdue and soon:
        return f"{_things(overdue)} overdue and {soon} {'is' if soon == 1 else 'are'} {ahead}."
    if overdue:
        return f"{_things(overdue)} overdue."
    if soon:
        return f"{_things(soon)} {ahead}."
    return f"Nothing is due in the next {DAYS_AHEAD} days."


def _things(count: int) -> str:
    """ "1 thing is", "3 things are" (the verb comes with it)."""
    return f"{count} thing is" if count == 1 else f"{count} things are"


def _mail_sentence(found: MailItems, source: str) -> str:
    """How many updates came from mail and how many look like they need the owner."""
    if not found.total:
        return "" if found.has_added else f"There are no new updates from {source}."
    text = f"You have {found.total} update{'s' if found.total != 1 else ''} from {source}."
    if found.needs_count == 1:
        return f"{text} {'It' if found.total == 1 else '1 of them'} looks like it needs you."
    if found.needs_count:
        return f"{text} {found.needs_count} of them look like they need you."
    return text
