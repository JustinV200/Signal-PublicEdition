"""Renders the digest layout as the HTML part of the email.

One 600px column in tables with inline styles (mail apps ignore most CSS), sized for a
phone: 16-17px text, big headings with a rule under them, plenty of space. Nothing relies on
colour: headings are big and ruled, and a warning starts with the word "Warning". A small
<style> block only adds a dark theme and tighter side padding on narrow screens; the inline
styles are the light theme, which every client shows. No images, scripts, forms, remote fonts
or tracking, and the only link is the news story's own. Every value goes through
html.escape(quote=True).
"""

import re
from html import escape as html_escape

from mail_digest.digest_email.render.layout import Entry, Layout, Section

# Light theme (the inline styles). Text on white is at least 4.5:1 (checked in the tests).
INK, SUB, LINK = "#1c2330", "#5b6472", "#0b4fb3"
PAGE_BG, CARD_BG, EDGE = "#f3f4f6", "#ffffff", "#d9dce1"
# The dark theme, applied by the style block when the reader's app asks for dark.
DARK = {"page": "#14171c", "card": "#1d222a", "ink": "#eceff4", "sub": "#b4bcc9", "link": "#8db8ff"}
DARK_EDGE = "#4a5260"
FONT = "Arial,Helvetica,sans-serif"
STYLE = f"""<style>
:root {{ color-scheme: light dark; supported-color-schemes: light dark; }}
@media (max-width: 480px) {{
  .pad {{ padding-left: 18px !important; padding-right: 18px !important; }}
  .day {{ font-size: 22px !important; line-height: 28px !important; }}
}}
@media (prefers-color-scheme: dark) {{
  .page {{ background: {DARK["page"]} !important; }}
  .card {{ background: {DARK["card"]} !important; border-color: {DARK_EDGE} !important; }}
  .ink {{ color: {DARK["ink"]} !important; }}
  .sub {{ color: {DARK["sub"]} !important; }}
  .link {{ color: {DARK["link"]} !important; }}
  .rule {{ border-color: {DARK["ink"]} !important; }}
  .edge {{ border-color: {DARK_EDGE} !important; }}
}}
</style>"""
# Mail apps link a bare domain or address by themselves. A zero-width non-joiner after the dots
# inside a domain and after every "@" (HTML only; the plain text stays as written) stops it and
# doesn't show.
ZWNJ = chr(0x200C)
DOMAIN_DOT = re.compile(r"(?<=[A-Za-z0-9])\.(?=[A-Za-z0-9])")
TABLE = 'role="presentation" width="100%" cellpadding="0" cellspacing="0"'


def escape(value: str, quote: bool = True) -> str:
    """value escaped for HTML text (or an attribute) with links stopped (see ZWNJ)."""
    return html_escape(
        DOMAIN_DOT.sub(lambda dot: "." + ZWNJ, value).replace("@", "@" + ZWNJ), quote
    )


def render_html(layout: Layout, title: str) -> str:
    """The layout as one HTML document; title is the page's <title> (the subject)."""
    rows = [_head_row(layout), *[_section_row(section) for section in layout.sections]]
    rows.append(_footer_row(layout))
    card = (
        f'<table {TABLE} class="card ink" style="max-width:600px;background:{CARD_BG};'
        f'border:1px solid {EDGE};border-radius:10px;font-family:{FONT};color:{INK};">'
    )
    page = f'<table {TABLE} class="page" style="background:{PAGE_BG};">'
    return "\n".join(
        [
            "<!doctype html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="color-scheme" content="light dark">',
            '<meta name="supported-color-schemes" content="light dark">',
            f"<title>{escape(title, quote=True)}</title>",
            STYLE,
            "</head>",
            f'<body class="page" style="margin:0;padding:0;background:{PAGE_BG};">',
            page,
            '<tr><td align="center" style="padding:20px 10px;">',
            card,
            *rows,
            "</table>",
            "</td></tr>",
            "</table>",
            "</body>",
            "</html>",
            "",
        ]
    )


def _cell(inner: str, top: int = 34, bottom: int = 0) -> str:
    """One full-width row of the card, with its own top and bottom space."""
    return f'<tr><td class="pad" style="padding:{top}px 26px {bottom}px;">{inner}</td></tr>'


def _text(value: str, size: int, line: int, top: int, tone: str = "ink") -> str:
    """A paragraph of escaped text; tone is "ink" or "sub" (the quieter grey)."""
    color = INK if tone == "ink" else SUB
    style = f"margin:{top}px 0 0;font-size:{size}px;line-height:{line}px;color:{color};"
    return f'<p class="{tone}" style="{style}">{escape(value, quote=True)}</p>'


def _head_row(layout: Layout) -> str:
    """The title, the date, the summary and any warnings."""
    day_style = f"margin:4px 0 0;font-size:26px;line-height:32px;color:{INK};"
    inner = _text("Signal digest", 14, 20, 0, "sub")
    inner += f'<h1 class="ink day" style="{day_style}">{escape(layout.day, quote=True)}</h1>'
    inner += _text(layout.summary, 17, 26, 16)
    box = (
        f"margin:18px 0 0;padding:10px 14px;border:2px solid {INK};border-radius:6px;"
        f"font-size:16px;line-height:24px;color:{INK};"
    )
    for warning in layout.warnings:
        inner += (
            f'<div class="rule ink" style="{box}">'
            f"<strong>Warning:</strong> {escape(warning, quote=True)}</div>"
        )
    return _cell(inner, top=28)


def _section_row(section: Section) -> str:
    """A section's heading and rule, then its entries, bullets, note or empty text."""
    rule = (
        f"margin:0;padding-bottom:8px;border-bottom:2px solid {INK};"
        f"font-size:19px;line-height:24px;color:{INK};"
    )
    heading = f'<h2 class="rule ink" style="{rule}">{escape(section.heading, quote=True)}</h2>'
    parts = [_entry(entry, first=index == 0) for index, entry in enumerate(section.entries)]
    if section.bullets:
        parts.append(_bullets(section.bullets))
    if not (section.entries or section.bullets):
        parts.append(_text(section.empty, 16, 24, 16, "sub"))
    if section.note:
        parts.append(_text(section.note, 16, 24, 18, "sub"))
    return _cell(heading + "".join(parts))


def _bullets(bullets: tuple[str, ...]) -> str:
    """A plain list, one item per line."""
    items = "".join(
        f'<li style="margin:6px 0 0;">{escape(bullet, quote=True)}</li>' for bullet in bullets
    )
    style = f"margin:14px 0 0;padding-left:22px;font-size:16px;line-height:24px;color:{INK};"
    return f'<ul class="ink" style="{style}">{items}</ul>'


def _entry(entry: Entry, first: bool) -> str:
    """A bold title (linked if it has a link), its sentences, then its small notes."""
    title = escape(entry.title, quote=True)
    if entry.link:
        link_style = f"color:{LINK};text-decoration:underline;"
        href = html_escape(entry.link, quote=True)  # the real link: left exactly as it is
        title = f'<a class="link" href="{href}" style="{link_style}">{title}</a>'
    top = 18 if first else 26
    style = f"margin:{top}px 0 0;font-size:17px;line-height:24px;color:{INK};"
    out = f'<h3 class="ink" style="{style}">{title}</h3>'
    if entry.body:
        out += _text(entry.body, 16, 24, 4)
    if entry.more:
        out += _text(entry.more, 16, 24, 4)
    for note in entry.meta:
        out += _text(note, 13, 20, 4, "sub")
    return out


def _footer_row(layout: Layout) -> str:
    """The hidden-to-dos note, then the closing sentence under a thin line."""
    inner = "".join(_text(note, 14, 21, 0, "sub") for note in layout.footer_notes)
    top = 18 if layout.footer_notes else 0
    style = (
        f"margin:{top}px 0 0;padding-top:16px;border-top:1px solid {EDGE};"
        f"font-size:13px;line-height:20px;color:{SUB};"
    )
    inner += f'<p class="sub edge" style="{style}">{escape(layout.footer, quote=True)}</p>'
    return _cell(inner, top=36, bottom=26)
