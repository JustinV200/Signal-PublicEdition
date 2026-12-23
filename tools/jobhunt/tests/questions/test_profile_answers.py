"""The profile.md writer: never overwrites a different answer, never touches other bytes."""

from datetime import date

import pytest

from jobhunt_tool.questions.model import AnswerConflict, Question
from jobhunt_tool.questions.profile import SECTION_HEADING, read_answers, write_answer

TODAY = date(2026, 12, 15)
BASE = "# Profile\n\nName: Robin\n"


def _question(text: str = "Referred by") -> Question:
    return Question("q-0123456789", text, "text", (), (), ())


def _no_section(tmp_path) -> None:
    path = tmp_path / "p.md"
    path.write_text(BASE, encoding="utf-8", newline="")
    assert write_answer(path, _question(), "Sam", TODAY) is True
    text = path.read_text(encoding="utf-8")
    assert text.startswith(BASE)
    assert text.count(SECTION_HEADING) == 1
    assert text.count("<!-- q-0123456789 -->") == 1


def _same_answer_again(tmp_path) -> None:
    path = tmp_path / "p.md"
    path.write_text(BASE, encoding="utf-8", newline="")
    write_answer(path, _question(), "Sam", TODAY)
    before = path.read_bytes()
    assert write_answer(path, _question(), "Sam", date(2027, 1, 1)) is False
    assert path.read_bytes() == before


def test_a_line_signed_with_a_name_still_compares_as_the_same_answer(tmp_path):
    path = tmp_path / "p.md"
    path.write_text(BASE, encoding="utf-8", newline="")
    write_answer(path, _question(), "Sam", TODAY)
    path.write_bytes(path.read_bytes().replace(b"(owner, ", b"(Sam, "))
    before = path.read_bytes()

    assert write_answer(path, _question(), "Sam", TODAY) is False
    assert path.read_bytes() == before


def _different_answer_conflicts(tmp_path) -> None:
    path = tmp_path / "p.md"
    path.write_text(BASE, encoding="utf-8", newline="")
    write_answer(path, _question(), "Sam", TODAY)
    before = path.read_bytes()
    with pytest.raises(AnswerConflict) as conflict:
        write_answer(path, _question(), "Alex", TODAY)
    assert "Sam" in conflict.value.old and "Alex" in conflict.value.new
    assert path.read_bytes() == before


def _replace_keeps_crlf(tmp_path) -> None:
    path = tmp_path / "p.md"
    path.write_bytes(BASE.replace("\n", "\r\n").encode())
    write_answer(path, _question(), "Sam", TODAY)
    other = Question("q-aaaaaaaaaa", "Other", "text", (), (), ())
    write_answer(path, other, "keep", TODAY)
    before = path.read_bytes()
    assert write_answer(path, _question(), "Alex", TODAY, replace=True) is True
    after = path.read_bytes()
    assert b"\n" not in after.replace(b"\r\n", b"")
    old, new = before.split(b"\r\n"), after.split(b"\r\n")
    assert [a for a, b in zip(old, new, strict=True) if a != b] == [
        next(line for line in old if b"Sam" in line)
    ]


def _lands_inside_the_section(tmp_path) -> None:
    path = tmp_path / "p.md"
    path.write_text(f"{BASE}\n{SECTION_HEADING}\n\nintro\n\n## Accounts\nx\n", encoding="utf-8")
    write_answer(path, _question(), "Sam", TODAY)
    text = path.read_text(encoding="utf-8")
    assert text.index("q-0123456789") < text.index("## Accounts")
    assert text.endswith("## Accounts\nx\n")


def _todo_line_is_not_an_answer(tmp_path) -> None:
    line = '- Form question "A": TODO(owner) (owner, 2026-12-15) <!-- q-0123456789 -->'
    assert read_answers(f"{SECTION_HEADING}\n{line}\n") == {}
    assert list(read_answers(f"{SECTION_HEADING}\n{line.replace('TODO(owner)', 'Yes')}\n")) == [
        "q-0123456789"
    ]


def _outside_text_is_sanitised(tmp_path) -> None:
    path = tmp_path / "p.md"
    path.write_text(BASE, encoding="utf-8", newline="")
    write_answer(path, _question('Say "hi" --> now <!-- x'), "a\nb -->", TODAY)
    added = path.read_text(encoding="utf-8").splitlines()[-1]
    assert added.count("-->") == 1 and "<!-- x" not in added and '"hi"' not in added
    assert added.endswith("a / b (owner, 2026-12-15) <!-- q-0123456789 -->")
    # TODO(owner) in the form's own text must not make the answer read as unanswered
    other = Question("q-bbbbbbbbbb", "Fix TODO(owner) now", "text", (), (), ())
    write_answer(path, other, "ok", TODAY)
    assert "q-bbbbbbbbbb" in read_answers(path.read_text(encoding="utf-8"))
    # removing one marker must not rebuild the other
    tricky = Question("q-cccccccccc", "a <!-TODO(owner)- b TODO(ow<!--ner)", "text", (), (), ())
    write_answer(path, tricky, "ok", TODAY)
    line = next(ln for ln in path.read_text(encoding="utf-8").splitlines() if "q-cccccccccc" in ln)
    assert line.count("<!--") == 1 and "TODO(owner)" not in line


@pytest.mark.parametrize(
    "scenario",
    [
        _no_section,
        _same_answer_again,
        _different_answer_conflicts,
        _replace_keeps_crlf,
        _lands_inside_the_section,
        _todo_line_is_not_an_answer,
        _outside_text_is_sanitised,
    ],
)
def test_profile_writer_is_idempotent_and_never_overwrites(scenario, tmp_path) -> None:
    scenario(tmp_path)
