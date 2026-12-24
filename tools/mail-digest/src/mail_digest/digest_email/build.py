"""Builds the digest email from life/: what's due, what's overdue, and the run's new mail.

The runner (trusted code, never the model) builds it after a run and mails it to
the owner (send.py). Checker v2 will build the same email after its checks, so this
only reads life/ and takes the new lines as a parameter.

The email is one structure (render/layout.py) rendered twice, as plain text (render/text.py)
and as HTML (render/html.py), in the same order: a summary, any warnings, "Needs you", "Overdue",
"Coming up", "Good to know", "No date" and the top news story, then a footer. Sections with
nothing in them are left out (except "Coming up", which says so),
todos are said in words
(words.py), and the ones that are stale are only counted. The model only supplies plain-words
explanations of its new inbox lines (explain.py checks them); every other word, and every
count, is made here. The new lines already passed the KB guard's line rules (no links, no
markup); the footer says the email is a summary.
"""

import logging
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

from mail_digest.claude import Explanation
from mail_digest.deadlines import OPEN_TODO
from mail_digest.digest_email import sections
from mail_digest.digest_email.explain import match_explanations
from mail_digest.digest_email.mail import new_mail
from mail_digest.digest_email.news import NewsStory
from mail_digest.digest_email.render import Layout, render_html, render_text
from mail_digest.digest_email.words import Item, full_day, parse_item
from mail_digest.kb import find_plan
from mail_digest.rollover import TemplateError, fill_template, template_todos, week_of
from mail_digest.settings import MAX_EMAIL_HTML_CHARS

log = logging.getLogger(__name__)

SUBJECT_FORMAT = "Signal digest {day}"
DAYS_PER_WEEK = 7
# Overdue up to this many days is listed; older is hidden. Undated and carried this
# many days or more is hidden.
OVERDUE_DAYS = 7
OLD_UNDATED_DAYS = 14
FOOTER = (
    "Made by Signal from your week plan and new mail. Items from mail are summaries, "
    "so check the original before acting on one."
)


@dataclass(frozen=True)
class DigestEmail:
    """One digest email: its subject, plain-text body and HTML version.

    html is "" when it couldn't be built or came out too long: the plain text still goes out.
    """

    subject: str
    body: str
    html: str = ""


@dataclass(frozen=True)
class Extras:
    """What a run adds to the email besides the plans and its new lines.

    warnings: the runner's own problems, shown under the summary. items: the model's
    explanations of its new inbox lines (explain.py checks them). news: the top story.
    source: where the new lines came from, as the summary says it ("your mail").
    """

    warnings: tuple[str, ...] = ()
    items: tuple[Explanation, ...] = ()
    news: NewsStory | None = None
    source: str = "your mail"


NO_EXTRAS = Extras()


@dataclass
class Buckets:
    """The open todos sorted by how the email treats them."""

    soon: list[Item] = field(default_factory=list)
    later: int = 0
    overdue: list[Item] = field(default_factory=list)
    no_date_overdue: list[Item] = field(default_factory=list)
    undated: list[Item] = field(default_factory=list)
    hidden: list[Item] = field(default_factory=list)


def build_digest_email(
    life_dir: Path, today: date, new_lines: dict[str, list[str]], extras: Extras = NO_EXTRAS
) -> DigestEmail:
    """The email for today (see the module docstring).

    new_lines maps a path relative to life/ to the lines a run added or changed in it
    (files with none are left out). extras: warnings, the model's explanations, the news.
    Raises OSError or UnicodeDecodeError if a plan exists but can't be read as UTF-8.
    """
    subject = SUBJECT_FORMAT.format(day=today.isoformat())
    layout = build_layout(life_dir, today, new_lines, extras)
    return DigestEmail(subject, render_text(layout), _html_or_empty(layout, subject))


def build_layout(
    life_dir: Path, today: date, new_lines: dict[str, list[str]], extras: Extras
) -> Layout:
    """The email's sections in reading order (see the module docstring)."""
    placeholders = _placeholders(life_dir, today)
    buckets = sort_items(_plan_items(life_dir, today, placeholders), today)
    printed = [*buckets.soon, *buckets.overdue, *buckets.no_date_overdue]
    printed += buckets.undated[: sections.MAX_UNDATED]
    mail = new_mail(new_lines, today, {item.key for item in printed}, placeholders)
    found = sections.mail_items(mail, match_explanations(mail.inbox, extras.items))
    overdue = len(buckets.overdue) + len(buckets.no_date_overdue)
    parts = [
        sections.needs_section(found),
        sections.overdue_section(buckets.overdue, buckets.no_date_overdue, today),
        sections.coming_up_section(buckets.soon, buckets.later, today),
        sections.good_section(found, mail.other),
        sections.no_date_section(buckets.undated),
        sections.news_section(extras.news),
    ]
    notes = (_hidden_line(buckets.hidden),) if buckets.hidden else ()
    return Layout(
        day=full_day(today),
        summary=sections.summary(overdue, len(buckets.soon), found, extras.source),
        warnings=extras.warnings,
        sections=tuple(part for part in parts if part is not None),
        footer_notes=notes,
        footer=FOOTER,
    )


def _html_or_empty(layout: Layout, title: str) -> str:
    """The HTML version, or "" if it can't be built or is too long (the text still goes out)."""
    try:
        page = render_html(layout, title)
    except Exception:
        # Anything at all: a broken HTML renderer must never cost the owner the digest.
        log.exception("couldn't build the digest email's HTML; sending plain text only")
        return ""
    if len(page) > MAX_EMAIL_HTML_CHARS:
        log.warning("the digest email's HTML is %d chars, too long; plain text only", len(page))
        return ""
    return page


def sort_items(items: list[Item], today: date) -> Buckets:
    """Sort items into what's due soon, overdue, undated and hidden (see the README).

    A todo with a real date today or later in its text is never hidden.
    """
    found = Buckets()
    for item in items:
        if item.due is None:
            age = (today - item.carried).days if item.carried else 0
            if age >= OLD_UNDATED_DAYS and not item.live:
                found.hidden.append(item)
            elif item.in_overdue:
                found.no_date_overdue.append(item)
            else:
                found.undated.append(item)
            continue
        ahead = (item.due.date() - today).days
        if ahead > DAYS_PER_WEEK:
            found.later += 1
        elif ahead >= 0:
            found.soon.append(item)
        elif ahead >= -OVERDUE_DAYS or item.live:
            found.overdue.append(item)
        else:
            found.hidden.append(item)
    found.soon.sort(key=lambda item: item.due)
    found.overdue.sort(key=lambda item: item.due, reverse=True)
    return found


def _plan_items(life_dir: Path, today: date, placeholders: set[tuple[str, str]]) -> list[Item]:
    """The open todos of this week's and next week's plans, once each, placeholders left out.

    Two lines are the same todo if they share tag, name, due day and words.
    """
    items: dict[tuple, Item] = {}
    for source, day in (("this", today), ("next", today + timedelta(days=DAYS_PER_WEEK))):
        plan = find_plan(life_dir, day)
        if plan is None:
            continue
        in_overdue = False
        lines = (life_dir / plan).read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines):
            if line.startswith("#"):
                in_overdue = line.strip().casefold() == "## overdue"
            is_open = OPEN_TODO.fullmatch(line)
            item = parse_item(line, today, _indented(lines[number + 1 :])) if is_open else None
            if item and not _is_placeholder(item, placeholders):
                item = replace(item, in_overdue=in_overdue, source=source)
                items.setdefault(item.key, item)
    return list(items.values())


def _indented(lines: list[str]) -> str:
    """The indented lines right at the start of lines (a todo's own, as the rollover sees it)."""
    found = []
    for line in lines:
        if not line.strip() or line[:1] not in (" ", "\t"):
            break
        found.append(line)
    return "\n".join(found)


def _is_placeholder(item: Item, placeholders: set[tuple[str, str]]) -> bool:
    """True for the template's own todo: same tag and name, and no due date of its own."""
    return item.base in placeholders and item.due is None


def _placeholders(life_dir: Path, today: date) -> set[tuple[str, str]]:
    """The tag and name of this week's plan template's own todos ("fill from backlog" etc.)."""
    try:
        template = fill_template(life_dir, "plan", week_of(today))
    except (TemplateError, OSError, UnicodeDecodeError):
        return set()  # no template to compare with: every todo counts
    items = (parse_item(line, today) for line in sorted(template_todos(template)))
    return {item.base for item in items if item}


def _hidden_line(hidden: list[Item]) -> str:
    """The line saying how many old to-dos were left out, and which plans still hold them."""
    sources = {item.source for item in hidden}
    where = {"this": "this week's plan", "next": "next week's plan"}.get(
        sources.pop() if len(sources) == 1 else "", "your week plans"
    )
    if len(hidden) == 1:
        return f"1 older to-do is hidden. It's still in {where}."
    return f"{len(hidden)} older to-dos are hidden. They're still in {where}."
