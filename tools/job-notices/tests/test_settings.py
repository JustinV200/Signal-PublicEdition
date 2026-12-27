"""The notice settings: nothing is sent until the runbook asks for it."""

from pathlib import Path

import pytest

from job_notices.settings import load_settings

EXAMPLE = Path(__file__).resolve().parents[2] / "jobhunt" / "templates" / "runbook.example.md"
PROFILE = "- Email to apply with: me@example.com\n"


def write(folder: Path, runbook: str, profile: str = PROFILE) -> Path:
    (folder / "runbook.md").write_text(runbook, encoding="utf-8")
    (folder / "profile.md").write_text(profile, encoding="utf-8")
    return folder


def test_a_runbook_from_before_these_settings_sends_nothing(tmp_path):
    old = "## Settings\n- Digest email every N applications: 10\n"
    settings = load_settings(write(tmp_path, old, profile="no address yet\n"))
    assert (settings.rundown_days, settings.weekly_total, settings.reply_emails) == (
        0,
        False,
        False,
    )
    assert settings.high_pay == 120_000


def test_the_shipped_runbook_turns_the_emails_on(tmp_path):
    settings = load_settings(write(tmp_path, EXAMPLE.read_text(encoding="utf-8")))
    assert (settings.rundown_days, settings.weekly_total, settings.reply_emails) == (3, True, True)
    assert settings.account == "me@example.com"


@pytest.mark.parametrize(
    ("runbook", "profile"),
    [
        ("- Employer reply emails: yes\n", "no address\n"),
        ("- High pay from: lots\n", PROFILE),
    ],
)
def test_a_setting_that_cannot_work_is_an_error(tmp_path, runbook, profile):
    with pytest.raises(ValueError):
        load_settings(write(tmp_path, runbook, profile))
