"""The job hunt provider: applications.csv, the run state, accounts and activity rows."""

import json
from datetime import date
from types import SimpleNamespace

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk.jobhunt import commands, provider
from signal_console.server.tool_pages.desk.jobhunt.applications import read_applications
from signal_console.server.tool_pages.desk.jobhunt.extras import read_extras

TODAY = date(2026, 12, 15)
HEADER = "date,company,title,location,url,ats,status,notes\n"
GOING = {"words": "a run is going (started 2026-12-15 11:00)", "fix": None, "command": None}
ENDED = {"words": "last run finished (2026-12-15 11:00)", "fix": None, "command": None}


@pytest.fixture(autouse=True)
def windows(monkeypatch):
    """These read status.ps1; test_jobhunt_commands.py covers the other OS."""
    monkeypatch.setattr(commands, "sys", SimpleNamespace(platform="win32"))


def _csv(tmp_path, text):
    path = tmp_path / "applications.csv"
    path.write_text(HEADER + text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("text", "dates_and_companies", "error"),
    [
        # Quoted commas stay in the field; a date mix gives newest first, file order on ties.
        (
            '2026-12-14,A,"Eng, Platform",,,,applied,\n'
            "2026-12-15,B,t,,,,applied,\n"
            "2026-12-15,C,t,,,,skipped-captcha,\n",
            [("2026-12-15", "C"), ("2026-12-15", "B"), ("2026-12-14", "A")],
            None,
        ),
        # An unclosed quote on line 3 keeps the rows before it and names the line.
        (
            '2026-12-15,A,t,,,,applied,\n2026-12-15,B,"t,,,,applied,\n',
            [("2026-12-15", "A")],
            "line 3",
        ),
        ("", [], None),
    ],
)
def test_read_applications(tmp_path, text, dates_and_companies, error):
    block, _ = read_applications(_csv(tmp_path, text), TODAY)

    assert [(r["date"], r["company"]) for r in block["rows"]] == dates_and_companies
    assert (error in block["error"]) if error else block["error"] is None


def test_read_applications_counts_links_and_statuses(tmp_path):
    path = _csv(
        tmp_path,
        "2026-12-15,A,t,,javascript:alert(1),,applied,\n"
        "2026-12-14,B,t,,https://x.example/1,,flagged-ref,note\n"
        "2026-12-12,C,t,,,,skipped-captcha,\n"
        "2026-12-01,D,t,,,,applied,\n",
    )

    block, all_rows = read_applications(path, TODAY)

    assert block["last7"] == {"applied": 1, "flagged": 1, "skipped": 1}
    assert (block["applied_today"], block["total"], len(all_rows)) == (1, 4, 4)
    by_company = {r["company"]: r for r in block["rows"]}
    assert by_company["A"]["url"] is None and by_company["B"]["url"] == "https://x.example/1"
    assert by_company["C"]["status"] == "skipped-captcha"


@pytest.fixture
def cli(monkeypatch):
    return FakeCli(monkeypatch, provider)


def _answer(cli, ctx, summary, code=0):
    script = str(ctx.repo_root / "tools" / "jobhunt" / "status.ps1")
    cli.answer((script,), json.dumps(summary) if summary is not None else "", code=code)


def _task(monkeypatch, row):
    async def read_status(*_args, **_kwargs):
        return {"autostart": row, "autostart_error": None}

    monkeypatch.setattr(provider, "read_status", read_status)


@pytest.mark.parametrize(
    ("summary", "code", "state", "at"),
    [
        (GOING, 0, "going", "2026-12-15 11:00"),
        (ENDED, 0, "finished", "2026-12-15 11:00"),
        (
            {"words": "last run stopped by you (2026-12-15 11:00)", "fix": None},
            0,
            "stopped",
            "2026-12-15 11:00",
        ),
        (
            {"words": "the last run (2026-12-15 11:00) ended with code 1", "fix": "See."},
            1,
            "failed",
            "2026-12-15 11:00",
        ),
        (None, 0, "unknown", None),
    ],
)
async def test_run_state_and_task(cli, ctx, monkeypatch, summary, code, state, at):
    log = ctx.repo_root / "tools/jobhunt/.logs"
    log.mkdir(parents=True)
    (log / "2026-12-15-110001.log").write_text("one\n\ntwo\n", encoding="utf-8")
    _answer(cli, ctx, summary, code)
    _task(monkeypatch, {"state": "off", "running": False, "next_run": "2026-12-15T20:00:00"})

    view = await provider.JobhuntProvider().view(ctx)

    assert view["run"]["state"] == state
    assert view["run"]["at"] == at
    assert view["task"] == {"state": "off", "running": False, "next_run": "2026-12-15T20:00:00"}
    assert view["log"] == (
        {"name": "2026-12-15-110001.log", "tail": ["one", "two"]} if state == "going" else None
    )


async def test_task_error_leaves_the_task_null(cli, ctx, monkeypatch):
    _answer(cli, ctx, ENDED)

    async def read_status(*_args, **_kwargs):
        raise ToolReadError("couldn't read setup's status: boom")

    monkeypatch.setattr(provider, "read_status", read_status)

    view = await provider.JobhuntProvider().view(ctx)

    assert view["task"] is None and "boom" in view["task_error"]


def test_accounts_never_leave_password_or_email(tmp_path):
    state = tmp_path / "tools/jobhunt/.state"
    state.mkdir(parents=True)
    blob = "AQAAANCMnd8BFdERjHoAwE"
    entry = {
        "email": "x@y.z",
        "status": "created",
        "password": blob,
        "updated": "2026-12-10T13:55:12.1234567-05:00",
    }
    accounts = {
        "acme.example.com": entry,
        "../bad": entry,
        "odd.example.com": {"status": "x"},
        "beta.example.com": {"status": "pending", "updated": "not a time"},
    }
    (state / "accounts.json").write_text(json.dumps(accounts), encoding="utf-8")

    advanced = read_extras(tmp_path)

    assert advanced["accounts"] == [
        {"host": "acme.example.com", "status": "created", "updated": "2026-12-10T13:55:12-05:00"},
        {"host": "beta.example.com", "status": "pending", "updated": None},
    ]
    assert blob not in json.dumps(advanced) and "x@y.z" not in json.dumps(advanced)


async def test_activity_after_the_baseline(cli, ctx, monkeypatch, rows):
    logs = ctx.repo_root / "tools/jobhunt/.logs"
    logs.mkdir(parents=True)
    apps = ctx.repo_root / "life/areas/job-search/applications.csv"
    apps.parent.mkdir(parents=True)
    apps.write_text(HEADER + "2026-12-15,Old,t,,,,applied,\n", encoding="utf-8")
    _task(monkeypatch, {"state": "on", "running": False, "next_run": None})
    jobhunt = provider.JobhuntProvider()
    _answer(cli, ctx, ENDED)
    await jobhunt.view(ctx)
    assert rows() == []

    (logs / "2026-12-15-110001.log").write_text("x", encoding="utf-8")
    _answer(cli, ctx, GOING)
    with apps.open("a", encoding="utf-8") as handle:
        handle.write("2026-12-15,Stripe,Eng,,,,applied,\n2026-12-15,Acme,Eng,,,,flagged-ref,\n")
    await jobhunt.view(ctx)
    _answer(cli, ctx, ENDED)
    await jobhunt.view(ctx)

    assert rows() == [
        "run started (2026-12-15-110001.log)",
        "applied: Stripe · Eng",
        "flagged: Acme · reference company, emailed to you",
        "run ended: last run finished (2026-12-15 11:00)",
    ]


async def test_an_unknown_read_or_a_csv_error_loses_no_row_and_adds_no_old_one(
    cli, ctx, monkeypatch, rows
):
    apps = ctx.repo_root / "life/areas/job-search/applications.csv"
    apps.parent.mkdir(parents=True)
    good = HEADER + "2026-12-15,A,t,,,,applied,\n2026-12-15,B,t,,,,applied,\n"
    apps.write_text(good, encoding="utf-8")
    _task(monkeypatch, {"state": "on", "running": False, "next_run": None})
    jobhunt = provider.JobhuntProvider()
    _answer(cli, ctx, GOING)
    await jobhunt.view(ctx)

    # status.ps1 says nothing and the CSV breaks after row A: neither is a change.
    _answer(cli, ctx, None)
    apps.write_text(HEADER + '2026-12-15,A,t,,,,applied,\n2026-12-15,B,"t,,,,applied,\n', "utf-8")
    await jobhunt.view(ctx)
    _answer(cli, ctx, ENDED)
    apps.write_text(good, encoding="utf-8")
    await jobhunt.view(ctx)

    assert rows() == ["run ended: last run finished (2026-12-15 11:00)"]


@pytest.mark.parametrize(
    ("files", "values"),
    [
        (
            ["resume.docx", "base.docx", "~$resume.docx", "notes.pdf"],
            ["none", "base.docx", "resume.docx"],
        ),
        (None, ["none"]),  # no resume folder yet
    ],
)
async def test_resume_files_choices(ctx, files, values):
    if files is not None:
        folder = ctx.repo_root / "life" / "areas" / "job-search" / "resume"
        folder.mkdir(parents=True)
        for name in files:
            (folder / name).write_bytes(b"")

    reply = await provider.PROVIDER.choices["resume-files"](ctx)

    assert [option["value"] for option in reply["options"]] == values
    assert reply["empty"] == ""
