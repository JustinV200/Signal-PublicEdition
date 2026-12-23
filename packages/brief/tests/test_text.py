"""Tests for signal_brief.text: strip_forbidden leaves only what check_text accepts."""

import pytest

from signal_brief import strip_forbidden
from signal_brief.text import check_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("plain text", "plain text"),
        ("a​b c\x00d️eㅤf", "abcdef"),
        ("line\nbreak\ttab", "linebreaktab"),
        ("\U000f0000private\ud800", "private"),
    ],
)
def test_strip_forbidden_output_passes_check_text(raw: str, expected: str) -> None:
    cleaned = strip_forbidden(raw)
    assert cleaned == expected
    assert check_text("title", cleaned, 200) == cleaned
