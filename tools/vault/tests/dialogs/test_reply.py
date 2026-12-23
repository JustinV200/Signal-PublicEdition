"""The `vault dialog` reply line: it round-trips, and anything else reads as `error`."""

import pytest

from vault.dialogs.reply import DialogReply, parse_reply, reply_line


@pytest.mark.parametrize(
    "reply", [DialogReply("added", "gh", "GitHub"), DialogReply("denied", "gh", "GitHub")]
)
def test_reply_lines_round_trip(reply):
    assert parse_reply(reply_line(reply)) == reply


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        ("hunter2", "error"),
        ("{}", "error"),
        ("", "error"),
        ('{"ok":true,"reason":"cancelled","id":"","name":""}', "error"),
        ('{"ok":false,"reason":"what","id":"x","name":""}', "error"),
        ('{"ok":false,"reason":"denied","id":"Bad Id","name":""}', "error"),
        ('log noise\n{"ok":false,"reason":"denied","id":"x","name":""}\n', "denied"),
    ],
)
def test_junk_reads_as_error_and_the_last_line_wins(stdout, expected):
    assert parse_reply(stdout).reason == expected


def test_reply_line_drops_an_invalid_id():
    assert '"id": ""' in reply_line(DialogReply("error", "Bad Id"))
