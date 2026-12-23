"""page_text: the readable text of a fetched page, which the web trigger hashes.

HTML is reduced to its text outside script, style, noscript and template (so a changing
script or style doesn't count as a change), with whitespace collapsed; anything else is
read as text. The charset comes from Content-Type, else UTF-8, with bad bytes replaced.
"""

import re
from html.parser import HTMLParser

DEFAULT_CHARSET = "utf-8"
HIDDEN_TAGS = {"script", "style", "noscript", "template"}
CHARSET = re.compile(r"charset=\"?([A-Za-z0-9._-]+)", re.IGNORECASE)


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in HIDDEN_TAGS:
            self._hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in HIDDEN_TAGS and self._hidden_depth:
            self._hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._hidden_depth:
            self.parts.append(data)


def page_text(body: bytes, content_type: str) -> str:
    """The page's text, whitespace collapsed to single spaces."""
    text = body.decode(_charset(content_type), errors="replace")
    if "html" in content_type.lower() or text.lstrip()[:1] == "<":
        parser = _TextParser()
        parser.feed(text)
        parser.close()
        text = " ".join(parser.parts)
    return " ".join(text.split())


def _charset(content_type: str) -> str:
    match = CHARSET.search(content_type)
    if not match:
        return DEFAULT_CHARSET
    try:
        "".encode(match[1])
    except LookupError:
        return DEFAULT_CHARSET
    return match[1]
