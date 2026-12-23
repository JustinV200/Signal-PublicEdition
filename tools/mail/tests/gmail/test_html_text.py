"""Tests for html_to_text: drops scripts and styles, keeps readable structure."""

import pytest

from mail_tool.gmail import html_to_text


def test_strips_script_style_and_title_but_keeps_text_and_structure() -> None:
    html = (
        "<html><head><title>Receipt</title><style>p {color: red}</style></head><body>"
        "<script>steal()</script><p>Hello&nbsp;&amp; welcome,</p>"
        "<div>Line   two<br>Line three</div><ul><li>one</li><li>two</li></ul></body></html>"
    )

    assert html_to_text(html) == "Hello & welcome,\n\nLine two\nLine three\n\n- one\n\n- two"


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ('<a href="https://x.io/v?t=1">click here</a>', "click here <https://x.io/v?t=1>"),
        ('<a href="mailto:a@b.c">mail</a><a href="javascript:x()">js</a>', "mailjs"),
        ('<a href="https://x.io">https://x.io</a>', "https://x.io"),
        ("<a>no href</a>", "no href"),
        ('<noscript><a href="https://evil">hidden</a></noscript>visible', "visible"),
        ('<noscript><a href="https://evil"></noscript>x</a>', "x"),
        ('<a href="https://x.io/a\nb c">go</a>', "go <https://x.io/abc>"),
    ],
)
def test_anchor_targets_kept_as_text_url_for_http_only(html: str, expected: str) -> None:
    assert html_to_text(html) == expected


def test_huge_tracking_url_is_truncated() -> None:
    out = html_to_text(f'<a href="https://x.io/{"a" * 5000}">go</a>')

    assert len(out) < 2100 and out.endswith("[url truncated]>")
