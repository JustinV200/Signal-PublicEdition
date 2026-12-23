"""Dialog text: hidden characters show, and a text the dialog would alter is refused."""

import pytest
from signal_confirm.sanitize import sanitize_message

from signal_console.rooms.errors import RoomsError
from signal_console.rooms.power import Question, is_plain, said

LABEL = "Member"


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Sam", "Sam"),
        ("a\u00a0b", "a<U+00A0>b"),
        (" a  b ", "<U+0020>a <U+0020>b<U+0020>"),
        ('a"b', "a<U+0022>b"),
        ("a\u202eb\u2028c\nd", "a<U+202E>b<U+2028>c<U+000A>d"),
        ("\u3164\u2800\U000e0041\ud800", "<U+3164><U+2800><U+E0041><U+D800>"),
    ],
)
def test_hidden_characters_are_written_out(text, shown):
    assert said(LABEL, text) == f'{LABEL}: "{shown}"'


def test_plain_text_is_tabs_line_breaks_and_what_shows():
    assert is_plain('a  "b"\t\r\n')
    assert not any(map(is_plain, ("a\u200bb", "a\u202e", "a\u00a0", "a\ufe0f", "\x00")))


def test_cuts_say_so_and_never_split_an_escape():
    assert said(LABEL, "abc\u200bdef", 6) == 'Member: "abc…" (cut)'
    assert said(LABEL, "") == "Member: (none)"
    with pytest.raises(RoomsError):
        said(LABEL, None)


@pytest.mark.parametrize(
    "lines",
    [
        ("x" * 1901,),
        ("short",) * 19,
        ("W" * 600,),
        ("a\nb",),
        ("two  spaces",),
        ("Key: \u202e1",),
    ],
)
def test_a_text_that_would_not_show_whole_is_refused(lines):
    with pytest.raises(RoomsError):
        Question("Title", lines).message()


def test_ours_come_first_and_what_passes_is_shown_unchanged():
    question = Question("T", ("ours",), ('Member: "x"',), ('Room name: "y"',))
    assert question.message() == 'ours\nMember: "x"\nRoom name: "y"'
    assert sanitize_message(question.message(), 2000) == question.message()
