"""The tracker emails: which jobs stand out, and when a rundown or weekly total is due."""

from datetime import date, datetime

import pytest

from job_notices import reports
from job_notices.cli import send_reports
from job_notices.settings import Settings
from job_notices.state import State, load_state, save_state
from job_notices.tracker import Job, read_jobs

HEADER = "date,company,title,location,url,ats,status,notes\n"


def make_job(status: str, notes: str = "", day: str = "2026-12-22", company: str = "Acme") -> Job:
    return Job(
        date.fromisoformat(day), company, "ML Engineer", "NYC", "https://x.co/1", status, notes
    )


@pytest.mark.parametrize(
    ("status", "notes", "is_standout"),
    [
        ("needs-info", "[pref: AI/ML] [pay: 140000-180000]", True),
        ("awaiting-approval", "[pref: AI/ML] [pay: $140,000 - $180,000]", True),
        ("applied", "[pref: AI/ML] [pay: 140000-180000]", False),
        ("needs-info", "[pref: none] [pay: 180000]", False),
        ("needs-info", "[pref: AI/ML] [pay: 90000-110000]", False),
        ("needs-info", "[pref: AI/ML] [pay: not listed]", False),
        ("failed", "posting closed; [pref: AI/ML] [pay: 180000]", False),
        ("partial", "retry#1 in progress 2026-12-22 [pref: AI/ML] [pay: 180000]", False),
    ],
)
def test_standouts_are_open_preferred_and_well_paid(status, notes, is_standout):
    job = make_job(status, notes)
    assert bool(reports.find_standouts([job], 120_000, [])) is is_standout
    assert reports.find_standouts([job], 120_000, [job.key]) == []


@pytest.mark.parametrize(
    ("through", "today", "expected"),
    [
        ("", "2026-12-26", ("2026-12-23", "2026-12-25")),
        ("2026-12-25", "2026-12-28", None),
        ("2026-12-25", "2026-12-29", ("2026-12-26", "2026-12-28")),
        # The PC was off: the gap is covered, not skipped.
        ("2026-12-25", "2027-01-02", ("2026-12-26", "2027-01-01")),
    ],
)
def test_rundown_covers_every_day_once(through, today, expected):
    period = reports.next_rundown(through, 3, date.fromisoformat(today))
    assert (period and tuple(d.isoformat() for d in period)) == expected


def test_emails_are_sent_once_and_weeks_are_counted_monday_to_sunday():
    jobs = [
        make_job("applied", day="2026-12-20"),
        make_job("applied", "[pref: AI/ML]", day="2026-12-21"),
        make_job("applied", day="2026-12-27"),
        make_job("needs-info", "record: none (nothing filled); asks for a transcript"),
    ]
    state, sent = State(), []
    settings = Settings(account="me@example.com")

    def run(now: str) -> list[str]:
        sent.clear()
        send_reports(jobs, settings, state, datetime.fromisoformat(now), sent.append, lambda: None)
        return [email.subject for email in sent]

    # The week before the first run isn't reported.
    assert run("2026-12-25T21:00") == ["Job rundown: 0 applications, Dec 22 to Dec 24"]
    assert "a question your profile doesn't answer. asks for a transcript" in sent[0].body
    assert run("2026-12-27T19:59") == []
    assert run("2026-12-27T20:00") == ["Weekly job total: 2 applications, Dec 21 to Dec 27"]
    assert "Total so far: 3 applications." in sent[0].body
    assert "- AI/ML: 1" in sent[0].body
    assert run("2026-12-27T23:00") == []


def test_tracker_and_state_round_trip(tmp_path):
    csv_path = tmp_path / "applications.csv"
    row = '2026-12-22,Acme,"Engineer, New Grad",NYC,https://x.co,ashby,Applied,'
    row += "record: applications/a.md; ok\n"
    csv_path.write_text(HEADER + row + "bad,Beta,Dev,,,,applied,\n", encoding="utf-8-sig")
    acme, beta = read_jobs(csv_path)
    assert (acme.title, acme.status, acme.record, acme.reason) == (
        "Engineer, New Grad", "applied", "applications/a.md", "ok",
    )  # fmt: skip
    assert beta.day is None
    save_state(tmp_path / "s.json", State(rundown_through="2026-12-24", replies=["a"]))
    assert load_state(tmp_path / "s.json").replies == ["a"]
    (tmp_path / "s.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        load_state(tmp_path / "s.json")
