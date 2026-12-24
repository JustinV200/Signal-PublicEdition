"""The digest email as one structure, which text.py and html.py each render.

Sections of entries, in the order the owner reads them. build.py fills it; the two
renderers only lay it out, so the plain text and the HTML always say the same things in
the same order. Every string here is plain text: the HTML renderer escapes it.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    """One item: a bold title, a sentence or two under it (body, then more), small notes and
    maybe a link.

    link is only ever the news story's own https link (news/story.py checks it).
    """

    title: str
    body: str = ""
    more: str = ""
    meta: tuple[str, ...] = ()
    link: str = ""


@dataclass(frozen=True)
class Section:
    """A headed part of the email.

    entries are shown first, then bullets (a plain list), then note (one plain line, such as
    "3 more due later."). empty is said instead when there are no entries and no bullets.
    """

    heading: str
    entries: tuple[Entry, ...] = ()
    bullets: tuple[str, ...] = ()
    note: str = ""
    empty: str = ""


@dataclass(frozen=True)
class Layout:
    """The whole email: title, summary, warnings, sections and what goes at the bottom.

    day: the date in full ("Wednesday, December 23"). footer_notes: plain lines above the
    footer sentence (the "older to-dos are hidden" line). footer: the closing sentence.
    """

    day: str
    summary: str
    warnings: tuple[str, ...]
    sections: tuple[Section, ...]
    footer_notes: tuple[str, ...]
    footer: str
