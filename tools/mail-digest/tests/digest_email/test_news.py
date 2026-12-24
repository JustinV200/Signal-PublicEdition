"""Tests for the top news story: parsing a feed, the link rule, and the limited fetch.

No test touches the internet: the download is faked, the opener is, or the server is one on
127.0.0.1 in this process.
"""

import http.server
import threading
import time
import urllib.error
import urllib.request

import pytest

from mail_digest.digest_email import news
from mail_digest.digest_email.news import fetch
from mail_digest.settings import NEWS_FEED_DEFAULT, NEWS_MAX_BYTES

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>Example News</title>
<item>
<title><![CDATA[Big story: markets &amp; more]]></title>
<link>https://www.news.example/a/1</link>
<description>A short summary of the story.</description>
</item>
<item><title>Second</title><link>https://www.news.example/a/2</link></item>
</channel></rss>"""


def _feed(item="", channel_title="Example News"):
    return f"<rss><channel><title>{channel_title}</title>{item}</channel></rss>".encode()


def test_the_first_item_is_the_story():
    story = news.parse_feed(FEED.encode())
    assert story == news.NewsStory(
        "Big story: markets & more",  # a CDATA title is text, unescaped once
        "A short summary of the story.",
        "Example News",
        "https://www.news.example/a/1",
    )


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-8-sig", "utf-8"])
def test_a_feed_in_another_encoding_is_read_as_text(encoding):
    text = FEED.replace('encoding="UTF-8"', "").replace("A short", "A shört")
    story = news.parse_feed(text.encode(encoding))
    assert story.title == "Big story: markets & more" and story.description.startswith("A shört")


def test_html_in_the_description_becomes_one_plain_line():
    wrapped = "&lt;p&gt;Words &amp;amp; more&lt;/p&gt;&lt;script&gt;x()&lt;/script&gt;\n\n  end"
    story = news.parse_feed(
        _feed(f"<item><title>T</title><description>{wrapped}</description></item>")
    )
    assert story.description == "Words & more x() end"
    long = "word " * 100
    story = news.parse_feed(
        _feed(f"<item><title>{long}</title><description>{long}</description></item>")
    )
    assert len(story.title) <= 150 and story.title.endswith("...")
    assert len(story.description) <= 220 and "\n" not in story.description


@pytest.mark.parametrize(
    "data",
    [
        b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "b">]><rss><channel/></rss>',
        b"<!doctype rss><rss><channel><item><title>T</title></item></channel></rss>",
        b'<!ENTITY x "y"><rss/>',
        '<!DOCTYPE rss [<!ENTITY a "b">]><rss/>'.encode("utf-16"),
        '<!DOCTYPE rss [<!ENTITY a "b">]><rss/>'.encode("utf-16-le"),
        '<!DOCTYPE rss [<!ENTITY a "b">]><rss/>'.encode("utf-16-be"),
        bytes([0xFF, 0xFE, 0xFD]) + b" not text",
        b"<rss><channel>",  # broken XML
    ],
    ids=[
        "doctype with entity",
        "bare doctype",
        "entity",
        "utf-16 with a doctype",
        "utf-16-le with a doctype",
        "utf-16-be with a doctype",
        "not text",
        "broken",
    ],
)
def test_a_bad_feed_is_refused_and_gives_no_story(data):
    assert news.fetch_story("https://feed.example/rss", lambda _url: data) is None


def test_a_feed_with_no_items_or_no_title_gives_no_story():
    assert news.parse_feed(_feed()) is None
    assert news.parse_feed(_feed("<item><description>no title</description></item>")) is None


@pytest.mark.parametrize(
    "link",
    [
        "http://www.news.example/a",
        "javascript:alert(1)",
        "https://user:pw@news.example/a",
        "https://news.example@evil.example/a",
        "https://@news.example/a",
        "https://news.example:8443/a",
        "https://localhost/a",
        "https://news.example/a b",
        'https://news.example/a"onmouseover="x',
        "//news.example/a",
        "https://news.example/" + "a" * 600,
        "",
    ],
)
def test_a_link_that_isnt_a_plain_https_address_is_dropped_but_the_story_stays(link):
    story = news.parse_feed(_feed(f"<item><title>T</title><link>{link}</link></item>"))
    assert story.title == "T" and story.link == ""


def test_any_failure_means_no_story_and_is_never_retried():
    calls = []

    def timed_out(url):
        calls.append(url)
        raise TimeoutError("timed out")

    assert news.fetch_story("https://feed.example/rss", timed_out) is None
    assert calls == ["https://feed.example/rss"]


def test_a_feed_over_the_size_limit_is_refused(monkeypatch):
    class Response:
        def __init__(self):
            self.sent = 0

        def read(self, size):
            self.sent += size
            return b"x" * size if self.sent <= NEWS_MAX_BYTES + 2 * size else b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class Opener:
        def open(self, request, timeout):
            assert timeout == 10 and request.get_header("User-agent") == fetch.USER_AGENT
            return Response()

    monkeypatch.setattr(urllib.request, "build_opener", lambda *handlers: Opener())
    with pytest.raises(ValueError, match="size limit"):
        fetch.download("https://feed.example/rss")
    assert news.fetch_story("https://feed.example/rss") is None


def test_only_https_addresses_are_fetched_and_followed():
    with pytest.raises(ValueError, match="https"):
        fetch.download("http://feed.example/rss")
    handler = fetch._HttpsOnlyRedirects()
    request = urllib.request.Request("https://feed.example/rss")
    with pytest.raises(urllib.error.URLError, match="isn't https"):
        handler.redirect_request(request, None, 302, "Found", {}, "http://feed.example/rss")
    followed = handler.redirect_request(
        request, None, 302, "Found", {}, "https://other.example/rss"
    )
    assert followed.full_url == "https://other.example/rss"


def test_the_feed_setting_defaults_can_be_turned_off_and_ignores_bad_values(tmp_path, monkeypatch):
    path = tmp_path / "mail-digest.toml"
    assert news.load_news_feed(path) == NEWS_FEED_DEFAULT  # no file
    for text, feed in [
        ('[news]\nfeed = ""\n', ""),
        ('[news]\nfeed = "https://other.example/rss.xml"\n', "https://other.example/rss.xml"),
        ('[news]\nfeed = "http://other.example/rss.xml"\n', NEWS_FEED_DEFAULT),
        ("[news]\nfeed = 5\n", NEWS_FEED_DEFAULT),
        ("[models]\ndigest = 'sonnet'\n", NEWS_FEED_DEFAULT),
        ("not toml [", NEWS_FEED_DEFAULT),
    ]:
        path.write_text(text, encoding="utf-8")
        assert news.load_news_feed(path) == feed

    def no_fetch(*args):
        raise AssertionError("an empty feed setting must not fetch anything")

    path.write_text('[news]\nfeed = ""\n', encoding="utf-8")
    monkeypatch.setattr(fetch, "download", no_fetch)
    assert news.top_story(path) is None


class _Drip(http.server.BaseHTTPRequestHandler):
    """A server that answers one byte at a time (the body), or waits before its headers."""

    def do_GET(self):
        if self.server.drip == "headers":
            self.server.stop.wait(30)
            return
        self.send_response(200)
        self.send_header("Content-Length", "1000")
        self.end_headers()
        for _ in range(1000):
            if self.server.stop.wait(0.3):
                return
            self.wfile.write(b"x")
            self.wfile.flush()

    def log_message(self, *args):
        pass


@pytest.fixture
def drip_server():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Drip)
    server.stop = threading.Event()
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.stop.set()
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("drip", ["headers", "body"])
def test_a_server_that_drips_cannot_hold_the_download_past_the_time_limit(
    drip_server, monkeypatch, drip
):
    """The socket timeout only limits one wait; the whole download is what's limited."""
    drip_server.drip = drip
    url = f"http://127.0.0.1:{drip_server.server_address[1]}/"
    monkeypatch.setattr(fetch, "NEWS_TIMEOUT_S", 1)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        fetch.run_limited(fetch.read_all, url, 1)
    assert time.monotonic() - started < 5


def test_an_error_in_the_download_thread_reaches_the_caller():
    def broken(url):
        raise OSError("down")

    with pytest.raises(OSError, match="down"):
        fetch.run_limited(broken, "https://feed.example/rss", 5)
    assert fetch.run_limited(lambda url: b"ok", "https://feed.example/rss", 5) == b"ok"
