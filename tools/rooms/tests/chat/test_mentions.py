"""@mention parsing and the "is it for me" check."""

import pytest

from signal_rooms.chat import find_mentions
from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.chat.mentions import mentions_me, own_labels

KEY = "cd" * 32


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("hi @Sam.", ("Sam",)),
        ("a@b.com", ()),
        ("@Sam @sam", ("Sam",)),
        ("@@x", ()),
        ("@Sam\u200cx", ("Samx",)),
        ("a\u200c@Sam", ()),
        (" ".join(f"@u{i}" for i in range(40)), tuple(f"u{i}" for i in range(32))),
    ],
)
def test_find_mentions(text, found):
    assert find_mentions(text) == found


@pytest.mark.parametrize(
    ("name", "mention", "mine"),
    [
        ("Ada Lovelace", "AdaLovelace", True),
        ("Ada Lovelace", "ada", True),
        (None, short_fingerprint(KEY).split("-")[0], True),
        ("Ada", short_fingerprint(KEY).lower(), True),
        ("Ada", "Bob", False),
        (None, "Ada", False),
    ],
)
def test_mentions_me(name, mention, mine):
    assert mentions_me((mention,), own_labels(name, KEY)) is mine
