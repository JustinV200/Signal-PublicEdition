"""The console's pages (index.html, mobile.html) served with the saved look already on <html>.

Without this the page paints Quiet Desk (the attributes the built HTML
carries) and switches once GET /api/settings/appearance answers, a flash on
every load; plan D14 rules out keeping the theme in localStorage to avoid it.
So the server writes the saved `data-theme` and `data-contrast` (`high` or
`off`, as the client's applyLook sets them) into the page's <html> tag. The
client still fetches the look and applies it, so the API stays the source of
truth; this only gets the first paint right. Shared by the local static route
and the phone door's.
"""

import html
import re
from pathlib import Path

from aiohttp import web

from signal_console.appearance import load_appearance

PAGE_NAMES = frozenset({"index.html", "mobile.html"})
# The page's opening <html ...> tag, and a data-theme or data-contrast attribute inside it.
HTML_START_TAG = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
LOOK_ATTRIBUTE = re.compile(r'\s+data-(?:theme|contrast)="[^"]*"', re.IGNORECASE)
HTML_TAG_NAME = "<html"


def page_with_look(page: Path, appearance_path: Path) -> web.Response:
    """`page` with the saved theme and High contrast set on its <html> tag.

    A missing or bad appearance file reads as the defaults (load_appearance),
    and a page with no <html> tag is served unchanged.

    Args:
        page: index.html or mobile.html in the built frontend.
        appearance_path: .state/appearance.json.

    Raises:
        OSError: The page couldn't be read (a rebuild emptied dist/ just now).
    """
    look = load_appearance(appearance_path)
    contrast = "high" if look["highContrast"] else "off"
    # The theme was checked against THEMES; escaped anyway, it's going into HTML.
    attributes = f' data-theme="{html.escape(look["theme"])}" data-contrast="{contrast}"'

    def set_look(match: re.Match[str]) -> str:
        tag = LOOK_ATTRIBUTE.sub("", match.group(0))
        return HTML_TAG_NAME + attributes + tag[len(HTML_TAG_NAME) :]

    text = HTML_START_TAG.sub(set_look, page.read_text(encoding="utf-8"), count=1)
    return web.Response(text=text, content_type="text/html")


# A helper: it serves no route. (registry.py)
ROUTES = ()
