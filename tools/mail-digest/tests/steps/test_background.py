"""Tests for mail_digest.steps.background: what `--now` starts."""

from pathlib import Path

from mail_digest.steps.background import background_command


def test_the_background_command_names_a_python_that_exists():
    assert Path(background_command()[0]).is_file()
