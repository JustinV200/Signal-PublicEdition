"""A news story from an RSS feed's text: parsing, cleaning and the link rule.

The feed is untrusted. It is decoded to text first (UTF-8, or UTF-16 with or without a BOM),
and that text, not the raw bytes, is checked for a DOCTYPE or ENTITY and then parsed. The
story's text is unescaped, stripped of tags and control characters and cut on a word; its
link is kept only if it is a plain https address.
"""

import html
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import urlsplit

from mail_digest.digest_email.words import cut

MAX_TITLE_CHARS = 150
MAX_DESCRIPTION_CHARS = 220
MAX_SOURCE_CHARS = 60
MAX_LINK_CHARS = 500
HTTPS_PORT = 443
TAG = re.compile(r"<[A-Za-z/!][^>]*>")
HOST = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+")
BAD_LINK_CHARS = re.compile(r"[\s<>\"'\\]")
DOCTYPE_OR_ENTITY = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)", re.IGNORECASE)
BOMS = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
)
# Without a BOM, a UTF-16 document starts with "<" next to a zero byte.
BARE_UTF16 = ((b"<\x00", "utf-16-le"), (b"\x00<", "utf-16-be"))


@dataclass(frozen=True)
class NewsStory:
    """The story: title, a short description, its source's name and its https link ("" if none)."""

    title: str
    description: str
    source: str
    link: str


def parse_feed(data: bytes) -> NewsStory | None:
    """The first item of an RSS feed's bytes as a story, or None if it has no titled item.

    Raises ValueError for a feed that can't be decoded or has a DOCTYPE or ENTITY, and
    ET.ParseError for XML that doesn't parse.
    """
    text = decode_feed(data)
    if DOCTYPE_OR_ENTITY.search(text):
        raise ValueError("the feed has a DOCTYPE or ENTITY")
    channel = ET.fromstring(text).find("channel")
    item = channel.find("item") if channel is not None else None
    if channel is None or item is None:
        return None
    title = clean_text(item.findtext("title"), MAX_TITLE_CHARS)
    if not title:
        return None
    return NewsStory(
        title=title,
        description=clean_text(item.findtext("description"), MAX_DESCRIPTION_CHARS),
        source=clean_text(channel.findtext("title"), MAX_SOURCE_CHARS),
        link=https_link((item.findtext("link") or "").strip()),
    )


def decode_feed(data: bytes) -> str:
    """The feed's text: UTF-8, or UTF-16 (BOM or not), strictly; raises ValueError if it isn't."""
    codec = "utf-8"
    for marker, name in (*BOMS, *BARE_UTF16):
        if data.startswith(marker):
            codec = name
            break
    try:
        return data.decode(codec).lstrip("﻿")
    except UnicodeDecodeError as error:
        raise ValueError(f"the feed isn't valid {codec}") from error


def clean_text(value: str | None, limit: int) -> str:
    """Feed text as one plain line: unescaped, tags and control characters out, cut on a word."""
    text = TAG.sub(" ", html.unescape(value or ""))
    text = "".join(" " if unicodedata.category(char)[0] == "C" else char for char in text)
    return cut(" ".join(text.split()), limit)


def https_link(value: str) -> str:
    """value if it's a plain https address (normal host, no credentials, port 443), else ""."""
    if not value or len(value) > MAX_LINK_CHARS or not value.isascii():
        return ""
    if BAD_LINK_CHARS.search(value):
        return ""
    if any(unicodedata.category(char)[0] == "C" for char in value):
        return ""
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return ""
    # Any "@" in the host part is refused, whatever the parser makes of it.
    is_plain = parts.scheme == "https" and "@" not in parts.netloc
    host = (parts.hostname or "").lower()
    return value if is_plain and HOST.fullmatch(host) and port in (None, HTTPS_PORT) else ""
