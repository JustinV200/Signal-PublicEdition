"""Tests for asks, answers and snoozes: the rules, the closing write, and the counts."""

from datetime import timedelta

import pytest
from support import at, log, make_paths

from signal_brief import (
    ANSWERED_REASON,
    NewEntry,
    answer_entry,
    append_entry,
    check_answer,
    compose,
    current_entries,
    find_entry,
    revert_op,
    snooze_entries,
)

NOW = at(21, 0)
CHOICE = {"type": "choice", "options": ["Send it", "Hold"]}


@pytest.mark.parametrize(
    "fields",
    [
        {"ask": {"type": "nope"}},
        {"ask": {"type": "yes_no", "extra": 1}},
        {"ask": {"type": "yes_no", "decline": False}},
        {"ask": {"type": "done", "decline": True}},
        {"ask": {"type": "choice", "options": ["only"]}},
        {"ask": {"type": "choice", "options": [str(n) for n in range(7)]}},
        {"ask": {"type": "choice", "options": ["a", "a"]}},
        {"ask": {"type": "choice", "options": ["a", "b" * 41]}},
        {"kind": "new", "ask": {"type": "yes_no"}},
        {"answer": "yes"},
        {"logger": "bad id!"},
    ],
)
def test_bad_ask_fields_are_refused(tmp_path, fields) -> None:
    new = NewEntry(**({"kind": "waiting", "title": "Send it?"} | fields))
    with pytest.raises(ValueError):
        append_entry(make_paths(tmp_path), new, NOW)


@pytest.mark.parametrize(
    ("ask", "value", "stored"),
    [
        ({"type": "yes_no"}, " Yes ", "yes"),
        (CHOICE, "Hold", "Hold"),
        ({"type": "text"}, "  hello  ", "hello"),
        ({"type": "done"}, "done", "done"),
        ({"type": "yes_no"}, "maybe", None),
        (CHOICE, "Rewrite", None),
        ({"type": "text"}, "  ", None),
        ({"type": "text"}, "a\nb", None),
        ({"type": "yes_no"}, 5, None),
        ({"type": "long_text"}, "a\nb", "a\nb"),
        ({"type": "long_text"}, "x" * 1001, None),
        ({"type": "date"}, "2027-06-01", "2027-06-01"),
        ({"type": "date"}, "2027-13-01", None),
        ({"type": "date"}, "June 1", None),
        ({"type": "yes_no", "decline": True}, "Decline to answer", "Decline to answer"),
        ({"type": "yes_no"}, "Decline to answer", None),
    ],
)
def test_answers_must_fit_the_ask(ask, value, stored) -> None:
    if stored is None:
        with pytest.raises(ValueError):
            check_answer(ask, value)
    else:
        assert check_answer(ask, value) == stored


def test_answer_closes_the_wait_once(tmp_path) -> None:
    paths = make_paths(tmp_path)
    asking = log(paths, "waiting", "Send it?", NOW, key="send", ask=CHOICE, logger="mgr-jobs")
    plain = log(paths, "waiting", "Look at this", NOW, key="look")

    done = answer_entry(paths, asking.ref, "Hold", NOW)
    assert (done.resolved, done.reason, done.content.answer) == (True, ANSWERED_REASON, "Hold")
    assert done.ref == asking.ref
    assert [e.ref for e in compose(paths, now=NOW).items] == [plain.ref]
    with pytest.raises(ValueError, match="already closed"):
        answer_entry(paths, asking.ref, "Hold", NOW)
    with pytest.raises(ValueError, match="doesn't take an answer"):
        answer_entry(paths, plain.ref, "yes", NOW)

    revert_op(paths, done.op, NOW)
    reopened = find_entry(current_entries(paths), asking.ref)
    assert reopened.is_open_wait and reopened.content.answer == ""


def test_snooze_hides_a_wait_until_it_wakes(tmp_path) -> None:
    paths = make_paths(tmp_path)
    first = log(paths, "waiting", "One", NOW, key="one")
    second = log(paths, "waiting", "Two", NOW, key="two")
    until = NOW + timedelta(hours=1)

    result = snooze_entries(paths, [first.ref, second.ref], until, NOW)
    brief = compose(paths, now=NOW)
    assert (brief.needs_you, len(brief.snoozed)) == (0, 2)

    # An unchanged re-log keeps the snooze; a changed one wakes it.
    log(paths, "waiting", "One", NOW, key="one")
    assert compose(paths, now=NOW).needs_you == 0
    log(paths, "waiting", "One, changed", NOW, key="one")
    assert [e.ref for e in compose(paths, now=NOW).items] == [first.ref]

    # Past `until` the other is back with nothing written.
    assert compose(paths, now=until + timedelta(minutes=1)).needs_you == 2
    revert_op(paths, result.op, NOW)
    assert compose(paths, now=NOW).needs_you == 2

    for bad in (NOW - timedelta(hours=1), NOW + timedelta(days=31)):
        with pytest.raises(ValueError):
            snooze_entries(paths, [first.ref], bad, NOW)


def test_long_answer_reads_back_whole(tmp_path) -> None:
    paths = make_paths(tmp_path)
    asking = log(paths, "waiting", "Tell us", NOW, key="tell", ask={"type": "long_text"})
    answer_entry(paths, asking.ref, "x" * 900, NOW)
    assert find_entry(current_entries(paths), asking.ref).content.answer == "x" * 900
