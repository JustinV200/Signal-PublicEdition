"""Receipt batches from peers, who has read what, and the sentences shown."""

import pytest

from signal_rooms.chat import Message
from signal_rooms.presence.receipts import Mark, batch_fields, further, parse_batch, seen_by
from signal_rooms.presence.words import seen_text, typing_text

AUTHOR = "ab" * 32
ROW = {"thread": "chat", "author": AUTHOR, "aseq": 1}


@pytest.mark.parametrize(
    ("fields", "ok"),
    [
        ({"marks": [ROW, {**ROW, "thread": "agent"}]}, True),
        ({"marks": []}, False),
        ({"marks": [ROW, {**ROW, "thread": "agent"}, ROW]}, False),
        ({"marks": [ROW, {**ROW, "aseq": 2}]}, False),
        ({"marks": [ROW], "extra": 1}, False),
        ({"marks": [{**ROW, "author": "zz"}]}, False),
        ({"marks": [{**ROW, "aseq": -1}]}, False),
    ],
)
def test_batch_table(fields, ok):
    marks = parse_batch(fields)
    assert (marks is not None) is ok
    if ok:
        assert batch_fields(marks) == fields


def _line(name: str, author: str, aseq: int) -> Message:
    return Message(name, author, aseq, 0, 0, "chat", name)


def test_seen_by_positions():
    thread = [_line("m0", "a", 1), _line("m1", "b", 1), _line("m2", "c", 1), _line("m3", "c", 2)]
    assert further(thread, [Mark("chat", "c", 99)]) is None  # a message we don't hold
    # a later mark first, then an old one (out of order): the reader never moves back
    assert further(thread, [Mark("chat", "c", 1), Mark("chat", "a", 1)]) == 2
    # b read up to m1, its own line, so it shows under m0; c's only earlier lines are others'
    assert seen_by(thread, {"b": 1, "c": 3, "a": 0}) == {"m0": ["b"], "m1": ["c"]}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (typing_text([]), ""),
        (typing_text(["Sam"]), "Sam is typing..."),
        (typing_text(["Sam", "Ali"]), "Sam and Ali are typing..."),
        (typing_text(["a", "b", "c"]), "Several people are typing..."),
        (seen_text(["Sam"], False), "Seen by Sam"),
        (seen_text(["a", "b", "c"], False), "Seen by a, b, c"),
        (seen_text(["a", "b", "c", "d"], False), "Seen by 4"),
        (seen_text(["a", "b"], True), "Seen by everyone"),
    ],
)
def test_words(text, expected):
    assert text == expected
