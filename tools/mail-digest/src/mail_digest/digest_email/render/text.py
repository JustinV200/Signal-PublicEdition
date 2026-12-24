"""Renders the digest layout as the plain-text part of the email.

Headings are in capitals and everything is separated by blank lines, in the same order as
the HTML (html.py). The body is capped at MAX_EMAIL_BODY_CHARS with its middle cut at a
line break, so the footer always stays.
"""

from mail_digest.digest_email.render.layout import Entry, Layout, Section
from mail_digest.settings import MAX_EMAIL_BODY_CHARS

TITLE = "SIGNAL DIGEST"
CUT_NOTE = "... (cut here: too long for one email; see your week plan and inbox in life/)"
BLANK = "\n\n"


def render_text(layout: Layout) -> str:
    """The layout as a plain-text body with a final newline, cut if it's too long."""
    blocks = [f"{TITLE}\n{layout.day}", layout.summary]
    blocks += [f"WARNING: {warning}" for warning in layout.warnings]
    blocks += [_section(section) for section in layout.sections]
    footer = BLANK.join([*layout.footer_notes, layout.footer])
    return _capped(BLANK.join(blocks), footer)


def _section(section: Section) -> str:
    """One section: its heading in capitals, then its entries, bullets, note or empty text."""
    parts = [section.heading.upper()]
    parts += [_entry(entry) for entry in section.entries]
    if section.bullets:
        parts.append("\n".join(f"- {bullet}" for bullet in section.bullets))
    if not (section.entries or section.bullets):
        parts.append(section.empty)
    if section.note:
        parts.append(section.note)
    return BLANK.join(parts)


def _entry(entry: Entry) -> str:
    """An entry's lines: title, body, more, link, then its small notes."""
    lines = [entry.title, entry.body, entry.more, entry.link, *entry.meta]
    return "\n".join(line for line in lines if line)


def _capped(head: str, footer: str) -> str:
    """head and footer as a body with a final newline, head cut at a line break if too long."""
    room = MAX_EMAIL_BODY_CHARS - len(footer) - 2
    if len(head) > room:
        head = head[: room - len(CUT_NOTE) - 1].rsplit("\n", 1)[0] + "\n" + CUT_NOTE
    return f"{head}{BLANK}{footer}\n"
