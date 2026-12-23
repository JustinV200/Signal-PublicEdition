"""`sessions list` and `status` print a row the daemon withheld fields from, without failing."""

from claude_sessions.cli.output import format_sessions, format_status


def test_a_withheld_row_prints() -> None:
    row = {"id": "s-1", "state": "idle", "claude_session_id": "c-1", "withheld": "hidden"}

    assert "(withheld)" in format_sessions([row])
    text = format_status(row)
    assert "repo path:      (withheld)" in text and "(withheld) / (withheld)" in text
