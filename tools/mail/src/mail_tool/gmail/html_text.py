"""html_to_text: plain text from an HTML email body, with the stdlib html.parser.

Scripts, styles and similar non-content elements are dropped. Block elements
become line breaks, list items get a "- " bullet, and whitespace is tidied, so
the model gets readable text without markup. Links keep their target as
"text <url>" (http/https only), since verification mails hide the URL in an href.
"""

import re
from html.parser import HTMLParser

# Elements whose text is never part of the message a person reads.
SKIPPED_TAGS = frozenset({"script", "style", "title", "noscript", "template"})
BLOCK_TAGS = frozenset(
    {
        "address", "article", "blockquote", "br", "div", "footer", "h1", "h2", "h3", "h4",
        "h5", "h6", "header", "hr", "li", "ol", "p", "pre", "section", "table", "tr", "ul",
    }
)  # fmt: skip
# Tracking links can be huge; one URL never takes more than this many characters.
MAX_URL_CHARS = 2000
URL_CUT_MARKER = "...[url truncated]"
_EXTRA_BLANK_LINES = re.compile(r"\n{3,}")


def _web_href(attrs: list[tuple[str, str | None]]) -> str | None:
    """Return the anchor's href if it is an http(s) URL, else None (mailto:, javascript:, ...)."""
    href = next((value for name, value in attrs if name == "href" and value), "")
    href = re.sub(r"\s", "", href)  # browsers ignore tabs/newlines inside URLs
    return href if href.lower().startswith(("http://", "https://")) else None


def _shorten(url: str) -> str:
    """Cut an over-long URL and mark the cut."""
    return url if len(url) <= MAX_URL_CHARS else url[:MAX_URL_CHARS] + URL_CUT_MARKER


class _TextCollector(HTMLParser):
    """Gathers text outside skipped elements, adding line breaks around blocks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0
        self._href: str | None = None  # target of the open <a>, if http(s)
        self._link_start = 0  # index in parts where that link's text begins

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = None if self._skip_depth else _web_href(attrs)
            self._link_start = len(self.parts)
        elif tag in SKIPPED_TAGS:
            self._skip_depth += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._close_link()
        elif tag in SKIPPED_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in BLOCK_TAGS and tag != "br":
            self.parts.append("\n")

    def _close_link(self) -> None:
        """Append the open link's URL after its text, unless the text already is the URL."""
        href, self._href = self._href, None
        if href is None or self._skip_depth:  # hidden content must not leak URLs
            return
        text = " ".join("".join(self.parts[self._link_start :]).split())
        if text != href:
            self.parts.append(f" <{_shorten(href)}>")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Convert an HTML document or fragment to readable plain text.

    Args:
        html: The HTML (entities are decoded).

    Returns:
        The text, with runs of spaces collapsed and at most one blank line in a row.
    """
    collector = _TextCollector()
    collector.feed(html)
    collector.close()
    # str.split() also splits on non-breaking spaces, which HTML mail is full of.
    lines = (" ".join(line.split()) for line in "".join(collector.parts).splitlines())
    return _EXTRA_BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()
