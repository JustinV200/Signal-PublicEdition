"""The news story the digest email asks for: the configured feed, fetched and parsed.

`[news] feed` in mail-digest.toml is the feed (default the BBC world feed, "" turns the
story off). Any failure is logged and gives no story, so the digest goes on; nothing is
retried.
"""

import logging
import tomllib
from collections.abc import Callable
from pathlib import Path

from mail_digest.digest_email.news import fetch
from mail_digest.digest_email.news.story import NewsStory, https_link, parse_feed
from mail_digest.settings import MODELS_PATH, NEWS_FEED_DEFAULT

log = logging.getLogger(__name__)


def no_news() -> NewsStory | None:
    """The default `fetch_news`: no story, no network (tests and checker runs use it)."""
    return None


def top_story(path: Path = MODELS_PATH) -> NewsStory | None:
    """The first story of the configured feed, or None (off, or any failure). Never raises."""
    feed = load_news_feed(path)
    return fetch_story(feed) if feed else None


def load_news_feed(path: Path = MODELS_PATH) -> str:
    """`[news] feed` in mail-digest.toml: the default if missing or bad, "" if turned off.

    Never raises: a bad value keeps the default, with a warning in the log.
    """
    try:
        table = tomllib.loads(path.read_text(encoding="utf-8")).get("news", {})
    except FileNotFoundError:
        return NEWS_FEED_DEFAULT
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or a TOML error
        log.warning("%s: can't read it (%s); using the default news feed", path.name, error)
        return NEWS_FEED_DEFAULT
    value = table.get("feed", NEWS_FEED_DEFAULT) if isinstance(table, dict) else NEWS_FEED_DEFAULT
    if value == "":
        return ""
    if isinstance(value, str) and https_link(value.strip()):
        return value.strip()
    log.warning("mail-digest.toml: news.feed isn't an https address; using the default")
    return NEWS_FEED_DEFAULT


def fetch_story(feed: str, download: Callable[[str], bytes] | None = None) -> NewsStory | None:
    """The first story of the RSS feed at `feed`, or None on any failure (logged). Never raises.

    download(url) returns the feed's bytes (default: the real, limited fetch); tests pass a fake.
    """
    try:
        return parse_feed((download or fetch.download)(feed))
    except Exception as error:
        # Anything at all: the news must never fail the digest. Not retried.
        log.warning("no top news story today (%s: %s)", type(error).__name__, error)
        return None
