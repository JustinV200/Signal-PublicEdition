"""Tests for the HTML version of the digest email: structure, escaping, nothing remote, contrast.

It is built from the same layout as the plain text, so the content tests live in
test_build.py; these check what only the HTML can get wrong.
"""

from datetime import date
from html.parser import HTMLParser

import pytest

from mail_digest.claude import Explanation
from mail_digest.digest_email import Extras, NewsStory, build_digest_email
from mail_digest.digest_email import build as build_module
from mail_digest.digest_email.build import NO_EXTRAS
from mail_digest.digest_email.render import html as html_module

TODAY = date(2026, 12, 23)
VOID = {"meta", "br", "hr", "img", "link", "input"}
EVIL = "<script>alert('x')</script> \"quoted\" & <img src=x onerror=y>"
NOTE = '- 2026-12-23 [alt] Sender: <b>bold</b> "hi" & more (mail)'
LINE = "- 2026-12-23 [alt] Shop Co: your parcel is late (mail)"


class Page(HTMLParser):
    """Collects what the checks need: headings in order, links, tags, and balance."""

    def __init__(self):
        super().__init__()
        self.stack, self.tags, self.headings, self.links = [], [], [], []
        self.title, self.lang, self._in = "", "", None

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.links += [value for name, value in attrs if name in ("href", "src", "action")]
        if tag == "html":
            self.lang = dict(attrs).get("lang", "")
        if tag in ("h2", "title"):
            self._in = tag
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack and self.stack.pop() == tag, f"unbalanced </{tag}>"
        self._in = None

    def handle_data(self, data):
        if self._in == "h2":
            self.headings.append(data)
        if self._in == "title":
            self.title += data


def _page(tmp_path, new_lines=None, extras=NO_EXTRAS):
    email = build_digest_email(tmp_path, TODAY, new_lines or {}, extras)
    parser = Page()
    parser.feed(email.html)
    assert parser.stack == []
    return email, parser


def test_the_page_is_well_formed_in_the_same_order_as_the_text(tmp_path):
    items = (Explanation(LINE, "A parcel is late", "It should arrive Friday.", True),)
    news = NewsStory("Big story", "Some words.", "Example News", "https://n.example/a?x=1&y=2")
    email, page = _page(tmp_path, {"inbox.md": [LINE]}, Extras(("careful",), items, news))
    assert (page.lang, page.title) == ("en", "Signal digest 2026-12-23")
    assert page.headings == ["Needs you", "Coming up", "Top news story"]
    text_order = [line.lower() for line in email.body.splitlines() if line.isupper()]
    assert [h.lower() for h in page.headings] == text_order[1:]  # after "signal digest"
    assert page.links == ["https://n.example/a?x=1&y=2"]  # the only link, and no other URL
    assert "&amp;y=2" in email.html  # the attribute is escaped
    assert "Warning:" in email.html and "prefers-color-scheme: dark" in email.html


def test_everything_from_mail_is_escaped_and_nothing_remote_is_loaded(tmp_path):
    news = NewsStory(EVIL, EVIL, EVIL, "https://n.example/a")
    extras = Extras((EVIL,), (), news)
    email, page = _page(tmp_path, {"inbox.md": [NOTE]}, extras)
    html = email.html
    assert "<script" not in html.lower() and "<img" not in html.lower() and "<b>" not in html
    assert "&lt;script&gt;" in html and "&quot;quoted&quot;" in html and "&lt;b&gt;bold" in html
    assert not {"script", "img", "form", "iframe", "link", "object"} & set(page.tags)
    assert "@import" not in html and "url(" not in html and "src" not in "".join(page.links)
    assert len(page.links) == 1 and "http://" not in html
    assert page.tags.count("a") == 1


def test_domains_and_addresses_are_broken_up_in_the_html_only(tmp_path):
    """A mail app links a bare domain or address by itself; an invisible break stops that."""
    line = "- 2026-12-23 [alt] Shop Co: see shop.example or write help@shop.example now (mail)"
    news = NewsStory("Big story", "Words.", "Example News", "https://n.example/a")
    email, page = _page(tmp_path, {"inbox.md": [line]}, Extras(news=news))
    zw = chr(0x200C)
    assert "shop.example" in email.body and "help@shop.example" in email.body  # text as written
    assert "shop." + zw + "example" in email.html and "help@" + zw + "shop." + zw in email.html
    assert "shop.example" not in email.html and "help@shop" not in email.html
    assert page.links == ["https://n.example/a"]  # the story's own link is left alone


def test_a_page_without_a_news_story_has_no_link_at_all(tmp_path):
    _email, page = _page(tmp_path)
    assert page.links == [] and "a" not in page.tags


def _luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first, second):
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize(
    ("text", "background"),
    [
        (html_module.INK, html_module.CARD_BG),
        (html_module.SUB, html_module.CARD_BG),
        (html_module.LINK, html_module.CARD_BG),
        (html_module.INK, html_module.PAGE_BG),
        (html_module.DARK["ink"], html_module.DARK["card"]),
        (html_module.DARK["sub"], html_module.DARK["card"]),
        (html_module.DARK["link"], html_module.DARK["card"]),
    ],
)
def test_text_contrast_is_at_least_4_5_to_1(text, background):
    assert _contrast(text, background) >= 4.5


def test_a_page_that_cant_be_built_or_is_too_long_still_sends_the_plain_text(tmp_path, monkeypatch):
    lines = [f"- 2026-12-23 [alt] Sender {n}: " + "x" * 280 + " (mail)" for n in range(400)]
    too_long = build_digest_email(tmp_path, TODAY, {"inbox.md": lines})
    assert too_long.html == "" and too_long.body.endswith("\n")

    def broken(layout, title):
        raise RuntimeError("renderer bug")

    monkeypatch.setattr(build_module, "render_html", broken)
    email = build_digest_email(tmp_path, TODAY, {})
    assert email.html == "" and email.body.startswith("SIGNAL DIGEST")
    assert "COMING UP" in email.body
