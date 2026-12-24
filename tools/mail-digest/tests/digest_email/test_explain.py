"""Tests for matching the model's explanations to the inbox lines a run really added.

The explanations are untrusted: one only counts for a line this run added, and only with
words that could sit in a KB line. Every new inbox line still shows up exactly once.
"""

from datetime import date

import pytest

from mail_digest.claude import Explanation
from mail_digest.digest_email import Extras, build_digest_email
from mail_digest.digest_email.explain import match_explanations
from mail_digest.digest_email.mail import InboxNote

TODAY = date(2026, 12, 23)
LINE = "- 2026-12-23 [alt] Shop Co: your parcel is late (mail)"
OTHER = "- 2026-12-23 [alt] Bank: your card is ready (mail)"


def _note(line):
    return InboxNote(line, line, "alt")


def _item(line=LINE, title="A parcel is late", meaning="It should arrive Friday.", needs=False):
    return Explanation(line, title, meaning, needs)


def test_an_item_matches_only_a_line_this_run_added_and_only_once():
    notes = [_note(LINE), _note(OTHER), _note(LINE)]
    items = [
        _item(),
        _item(title="A second try for the same line"),
        _item(line="- 2026-12-23 [alt] Never added by this run (mail)"),
    ]
    matched = match_explanations(notes, items)
    assert {index: item.title for index, item in matched.items()} == {0: "A parcel is late"}


@pytest.mark.parametrize(
    "words",
    [
        "See https://evil.example/x now",
        "Open www.evil.example",
        "Click [here](x) to verify",
        "A <b>bold</b> claim",
        "Use `code` here",
        "Pay &amp; go",
        "Your code is 482910",
        "Sign in at signal-login.com",
        "Write to jo@example",
        "Your code is 482 910",
        "Call 555 123 4567",
        "line one\nline two",
    ],
)
@pytest.mark.parametrize("field", ["title", "meaning"])
def test_links_markup_and_long_numbers_in_the_words_drop_the_item(field, words):
    item = _item(**{field: words})
    assert match_explanations([_note(LINE)], [item]) == {}


def test_a_title_is_required_but_an_empty_meaning_is_fine():
    assert match_explanations([_note(LINE)], [_item(title="  ")]) == {}
    assert 0 in match_explanations([_note(LINE)], [_item(meaning="")])


def test_every_new_inbox_line_shows_up_exactly_once_explained_or_not(tmp_path):
    lines = [LINE, OTHER, LINE, "- 2026-12-23 [alt] Gym: class moved to 6 PM (mail)"]
    items = (_item(), _item(line=OTHER, title="Card ready", meaning="Pick it up.", needs=True))
    new = {"inbox.md": lines}

    body = build_digest_email(tmp_path, TODAY, new, Extras(items=items)).body

    assert body.count("A parcel is late") == 1 and body.count("Card ready") == 1
    assert body.count("Shop Co\nYour parcel is late.") == 1  # the repeated line, in words
    assert body.count("Gym\nClass moved to 6 PM.") == 1
    assert body.count("From your alt account") == 2  # the two in words
    assert body.count("From Shop Co, to your alt account") == 1
    assert body.count("From Bank, to your alt account") == 1
    # The line that needs the owner is under "Needs you", not "Good to know".
    assert body.index("Card ready") < body.index("GOOD TO KNOW")


@pytest.mark.parametrize(
    "item",
    [
        _item(line="- 2026-12-23 [alt] Signal: confirm your sign-in (mail)"),
        _item(title="Signal sign-in check"),
        _item(meaning="Signal says confirm it was you."),
    ],
    ids=["from the line", "in the title", "in the meaning"],
)
def test_an_explanation_that_says_it_comes_from_signal_is_dropped(item):
    assert match_explanations([_note(item.line)], [item]) == {}


def test_two_items_for_one_line_that_disagree_the_one_that_needs_you_wins():
    for items in (
        [_item(title="Fine", needs=False), _item(title="Act now", needs=True)],
        [_item(title="Act now", needs=True), _item(title="Fine", needs=False)],
    ):
        matched = match_explanations([_note(LINE)], items)
        assert matched[0].title == "Act now" and matched[0].needs_you
