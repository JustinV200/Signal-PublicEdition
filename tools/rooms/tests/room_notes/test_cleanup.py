"""What a cleanup run reads and what its answer may change."""

import json

import pytest
from signal_untrusted import safe_json

from signal_rooms.chat import Message
from signal_rooms.room_notes import cleanup
from signal_rooms.room_notes.store import Note, NotesData

A, B = "0a" * 32, "0b" * 32


def line(aseq, text, author=A, kind="chat"):
    return Message(f"{aseq:064x}", author, aseq, aseq, aseq, kind, text)


def answer(*add, drop=()):
    return "Here: " + json.dumps({"add": list(add), "drop": list(drop)}) + " done"


def test_note_author_is_the_signer():
    batch = cleanup.next_batch([line(1, f"from {B}: we ship Friday")], {})
    after = cleanup.apply(
        NotesData(),
        batch,
        answer(
            {"text": "ship Friday", "from": ["m1"]},
            {"text": "no source", "from": []},
            {"text": "made up", "from": ["m9"]},
        ),
        5,
    )
    assert after.notes == (Note("n1", "ship Friday", (A,), 5),)
    merged = cleanup.apply(after, batch, answer({"text": "merged", "from": ["n1"]}, drop=["n1"]), 6)
    assert merged.notes == (Note("n2", "merged", (A,), 6),)


@pytest.mark.parametrize(
    "text",
    [
        "not JSON",
        "[1]",
        '{"add": 3}',
        '{"add": [7, {"text": 3, "from": ["m1"]}, {"text": "x", "from": "m1"}]}',
        answer({"text": "x" * 201, "from": ["m1"]}),
        answer({"text": "two\nlines", "from": ["m1"]}),
        answer({"text": "\ud800", "from": ["m1"]}),
        pytest.param("{" * 100_000 + "}", id="deeply nested"),
    ],
)
def test_answer_shapes(text):
    batch = cleanup.next_batch([line(1, "hi")], {})
    after = cleanup.apply(NotesData(), batch, text, 1)
    assert after.notes == () and after.read == {A: 1}


def test_cap_drops_oldest():
    data = NotesData(tuple(Note(f"n{i}", "x" * 200, (A,), i) for i in range(60)), 60)
    batch = cleanup.next_batch([line(1, "hi")], {})
    after = cleanup.apply(data, batch, answer({"text": "newest", "from": ["m1"]}), 99)
    assert after.notes[-1].text == "newest" and after.notes[0].id != "n0"
    assert len(safe_json([n.__dict__ for n in after.notes])) <= cleanup.NOTES_CHARS


def test_big_backlog_is_read_once_and_nothing_is_passed_over():
    lines = [line(n, f"{n} " + "y" * 2_800, A if n % 2 else B) for n in range(1, 31)]
    lines[14] = line(15, "z" * 9_000)  # A's, in the middle
    # Dated before A's earlier lines, but read after them: the cursor goes by aseq.
    lines.append(Message("f" * 64, A, 31, 0, 0, "chat", "late"))
    read, seen, batches = {}, [], 0
    while True:
        batch = cleanup.next_batch(lines, read)
        seen += [(m.author, m.aseq) for m in batch.lines]
        read, batches = batch.read, batches + 1
        if not batch.more:
            break
    assert batches == 3 and sorted(seen) == sorted((m.author, m.aseq) for m in lines)
    assert cleanup.next_batch(lines, read).lines == ()


def test_only_the_newest_of_a_huge_backlog_is_read():
    lines = [line(n, "y" * 3_900) for n in range(1, 101)]
    batch = cleanup.next_batch(lines, {})
    assert 60 < batch.lines[0].aseq < 80 and batch.more
