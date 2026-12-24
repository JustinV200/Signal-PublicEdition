"""Tests for how one todo line is worded in the digest email (placeholder names only)."""

from datetime import date

import pytest

from mail_digest.digest_email.words import parse_item

TODAY = date(2026, 12, 23)


@pytest.mark.parametrize(
    ("line", "words"),
    [
        ("- [ ] [chem-120] Reading quiz (due 2026-12-24 23:59) (mail)", "CHEM 120, Reading quiz"),
        ("- [ ] [garden-club] Demo day (due 2026-12-24)", "Garden Club, Demo day"),
        ("- [ ] [side-project] Fix it", "Side Project, Fix it"),
        ("- [ ] No tag here (due 2026-12-24)", "No tag here"),
        (
            "- [ ] [chem-120] Lab (due 2026-12-24; 90 min, one sitting) (site)",
            "CHEM 120, Lab (90 min, one sitting)",
        ),
        (
            "- [ ] [chem-120] Lab (due 2026-12-24, 90 min; carried from 12-01)",
            "CHEM 120, Lab (90 min)",
        ),
        ("- [ ] [chem-120] Lab (was due 2026-12-20; carried; late)", "CHEM 120, Lab (late)"),
        ("- [ ] [chem-120] Lab (carried from 12-01) (mail)", "CHEM 120, Lab"),
        (
            "- [ ] [chem-120] Lab 4 (due 2026-12-24; TODO: verify submitted)",
            "CHEM 120, Lab 4 (check this)",
        ),
        ("- [ ] [chem-120] Lab TODO: verify (due 2026-12-24)", "CHEM 120, Lab check this"),
        # Notes outside the due bracket, and unreadable markers, stay as written.
        ("- [ ] [chem-120] Lab (room 14) (due 2026-12-24)", "CHEM 120, Lab (room 14)"),
        ("- [ ] [chem-120] Lab (real date TBA)", "CHEM 120, Lab (real date TBA)"),
        (
            "- [ ] [chem-120] Lab (due TBA; link in Moodle)",
            "CHEM 120, Lab (due TBA; link in Moodle)",
        ),
        (
            "- [ ] [chem-120] Lab (2026-12-29 10:00, Main St)",
            "CHEM 120, Lab (2026-12-29 10:00, Main St)",
        ),
        ("- [ ] [chem-120] Lab (room (14)) (mail)", "CHEM 120, Lab (room (14))"),
        ("- [ ] [chem-120] Lab (due 2026-12-24 25:00)", "CHEM 120, Lab (due 2026-12-24 25:00)"),
        (
            "- [ ] [chem-120] Lab (due 2026-12-24 11:59 PM)",
            "CHEM 120, Lab (due 2026-12-24 11:59 PM)",
        ),
        ("- [ ] (room 14) (mail)", "(room 14)"),
        ("- [ ] [chem-120] " + "word " * 40 + "end (due 2026-12-24)", None),
    ],
)
def test_item_words(line, words):
    item = parse_item(line, TODAY)
    if words is None:  # too long: cut on a word with "..."
        assert len(item.text) <= 140 and item.text.endswith("word...")
    else:
        assert item.text == words
