"""Through-the-day texts: untrusted text cleaning, and the feed's hourly cap and digest."""

from datetime import UTC, datetime, timedelta

import pytest

from trading_desk.config import Notifier as NotifierConfig
from trading_desk.notify import ActivityFeed, OrderNote, clean_text, decision_texts, reason_line

START = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)  # 10:00 ET


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        # Newlines and control characters (an escape code, a line separator) become spaces.
        ("Acme beats\r\nguidance\x1b[31m up\u2028now", 100, "Acme beats guidance [31m up now"),
        # Links go whole, token and all, with or without a scheme.
        ("read https://x.io/a?token=SECRET1 and www.y.com/k=SECRET2 now", 100, "read and now"),
        # Bidi override, zero-width space and BOM can't hide or reorder text.
        ("a\u202eb\u200bc\ufeffd", 100, "a b c d"),
        ("abcdefghij", 8, "abcde..."),
    ],
)
def test_clean_text_makes_one_safe_trimmed_line(text, limit, expected):
    assert clean_text(text, limit) == expected


@pytest.mark.parametrize(
    ("catalyst", "why", "rationale", "expected"),
    [
        ("Q3 beat (10-27)", "momentum", "long text", "Catalyst: Q3 beat (10-27) · Why: momentum"),
        ("", "momentum", "r", "Catalyst: none stated · Why: momentum"),
        ("earnings", "", "rationale here", "Catalyst: earnings · Why: rationale here"),
        ("", "", "old rationale", "Why: old rationale"),
        ("", "", "", ""),
    ],
)
def test_reason_line(catalyst, why, rationale, expected):
    assert reason_line(catalyst, why, rationale) == expected


def test_reason_line_strips_links_and_is_cut_to_one_short_line():
    line = reason_line("see https://x.io/a?t=SECRET\nnow", "b", "")
    assert "http" not in line and "SECRET" not in line and "\n" not in line
    long = reason_line("c" * 200, "w", "")
    assert len(long) == 140 and long.endswith("...")


HELD = "[aggressive] Decision (escalation): BUY 10 XYZ blocked by pot_cap. Why: thin edge."


def test_feed_caps_texts_per_hour_and_rolls_extras_into_the_digest():
    feed = ActivityFeed(NotifierConfig(max_per_hour=2, digest_minutes=120))
    # A decision that placed an order goes whatever the cap, but still counts toward it.
    assert feed.admit("placed", START, is_must_send=True)
    assert [feed.admit(text, START) for text in ("t0", HELD)] == [True, False]
    feed.add_pass("XYZ (aggressive): no trade", START + timedelta(minutes=5))
    assert feed.take_digest(START + timedelta(minutes=119)) is None
    digest = feed.take_digest(START + timedelta(minutes=120))
    assert digest == (
        f"Since 10:00 ET. Held back by the hourly cap: {HELD[:-1]}. "
        "1 pass: XYZ (aggressive): no trade."
    )
    # The next window starts at the next entry, and stays digest_minutes after the last.
    feed.add_pass("ABC (aggressive): no trade", START + timedelta(hours=20))
    assert feed.take_digest(START + timedelta(hours=21)) is None
    later = feed.take_digest(START + timedelta(hours=22))
    assert later is not None and later.startswith("Since 06:00 ET. 1 pass: ABC")
    assert feed.admit("later", START + timedelta(hours=1))


def test_digest_keeps_held_texts_first_and_queues_what_does_not_fit():
    feed = ActivityFeed(NotifierConfig(digest_minutes=5, max_per_hour=1))
    for n in range(100):
        feed.add_pass(f"SYM{n} (aggressive): " + "x" * 40, START)
    assert [feed.admit(text, START) for text in ("sent", HELD)] == [True, False]
    digest = feed.take_digest(START + timedelta(minutes=5))
    assert digest is not None and len(digest) < 1000
    assert digest.startswith(
        f"Since 10:00 ET. Held back by the hourly cap: {HELD[:-1]}. 100 passes: SYM0 "
    )
    assert digest.endswith("more).")
    # Held texts past the length cap wait for the next digest; none is dropped.
    # A long held decision is never trimmed: every order in it comes through.
    notes = [OrderNote(f"BUY 10 S{n} at market", "placed", "r" * 190) for n in range(3)]
    (decision,) = decision_texts("aggressive", "escalation", notes, ())
    held = [decision] + [f"held{n} " + "y" * 150 for n in range(10)]
    assert not any(feed.admit(text, START) for text in held)
    digests = [feed.take_digest(START + timedelta(minutes=10 + 5 * n)) for n in range(4)]
    assert digests[-1] is None and "more next digest" in digests[0]
    sent = " ".join(digests[:-1])
    assert decision[:-1] in sent
    assert all(f"held{n} " in sent for n in range(10))
