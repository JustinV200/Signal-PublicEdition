"""Tests for the protected categories and the 48-hour deadline rule."""

from datetime import datetime

import pytest
from support import at, log, make_paths

from signal_brief import deadline_within, protected_reasons

NOW = datetime(2026, 12, 15, 10).astimezone()


@pytest.mark.parametrize(
    ("title", "priority", "expected"),
    [
        ("Rotate the API key", "normal", ("security",)),
        ("Approve PR 41", "normal", ("permissions",)),
        ("Pay the invoice", "normal", ("money",)),
        ("Reply to Sam", "normal", ("sends",)),
        ("Delete the old branch", "normal", ("deletes",)),
        ("Refund $40", "normal", ("money",)),
        ("Display bug in console", "normal", ()),  # "pay" only matches at a word start
        ("Tidy the README", "high", ("priority",)),
        ("Tidy the README", "normal", ()),
    ],
)
def test_protected_reasons(tmp_path, title, priority, expected) -> None:
    entry = log(make_paths(tmp_path), "waiting", title, at(20, 9), priority=priority)
    assert protected_reasons(entry, NOW) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("due tomorrow", True),
        ("by Friday", True),
        ("at 5pm", True),
        ("2026-12-16", True),  # under 48 hours
        ("12-14", True),  # past
        ("Dec 20", False),
        ("2026-12-20", False),
        ("2/30", True),  # no such date
        ("Tidy the README", False),
        ("Jan 2", False),  # next year is the nearest: 2027-01-02
    ],
)
def test_deadline_within(text, expected) -> None:
    assert deadline_within(text, NOW) is expected
