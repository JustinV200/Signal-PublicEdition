"""The comms providers: what each view reads and keeps out, the minute cache and the calendar's
fallback to its cache. The CLIs are faked; nothing talks to Google or a phone."""

import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fakes.comms_cases import (
    CASES,
    NOW,
    append_digest_log,
    log_line,
    save_digest_state,
    write,
)
from signal_brief import BriefPaths, NewEntry, append_entry, compose, load_deliveries, read_through

from signal_console.server.tool_pages import (
    ActivityLog,
    ProviderContext,
    ToolActivity,
    ToolReadError,
)
from signal_console.server.tool_pages.comms import ack_seen, calendar, mail, mail_digest
from signal_console.server.tool_pages.comms._shared import MinuteCache, cli
from signal_console.server.tool_pages.frame import CliResult
from signal_console.setup_cli import SetupRunner


@pytest.fixture
def ctx(tmp_path) -> ProviderContext:
    """A context on tmp_path with a fixed clock (no daemon: the comms providers don't use it)."""
    return ProviderContext(
        repo_root=tmp_path,
        setup=SetupRunner(["unused"], tmp_path),
        daemon=None,  # type: ignore[arg-type]
        activity=ToolActivity(ActivityLog(tmp_path / "activity"), "tool"),
        now=lambda: NOW,
    )


@pytest.fixture
def fake_cli(monkeypatch) -> SimpleNamespace:
    """Patches `cli.run`: `.answers` maps (project, *args) to a CliResult or an exception to
    raise, and `.calls` logs every command run."""
    fake = SimpleNamespace(answers={}, calls=[])

    async def run(project, *args, timeout_s=None):
        fake.calls.append((project, *args))
        answer = fake.answers[(project, *args)]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(cli, "run", run)
    return fake


@pytest.mark.parametrize("name", list(CASES))
async def test_view_reads_each_tool(name, ctx, tmp_path, fake_cli):
    case = CASES[name]
    case.arrange(tmp_path, fake_cli.answers)

    view = await case.provider().view(ctx)

    case.check(view, fake_cli.calls)


async def test_minute_cache_reads_once_a_minute():
    cache, reads = MinuteCache(), []

    async def read():
        reads.append(1)
        if len(reads) == 2:
            raise ToolReadError("down")
        return "fresh"

    assert await cache.get(NOW, read) == "fresh"
    assert await cache.get(NOW + timedelta(seconds=30), read) == "fresh"
    assert len(reads) == 1
    for at in (61, 90):  # the failed read at 61 s is held too: no third read at 90 s
        with pytest.raises(ToolReadError, match="down"):
            await cache.get(NOW + timedelta(seconds=at), read)
    assert len(reads) == 2


@pytest.mark.parametrize(
    ("answer", "kind", "has_cache", "fix_has_cache_clause"),
    [
        (CliResult(2, "", "calendar: error: The sign-in has expired"), "failed", True, True),
        (ToolReadError("calendar agenda didn't answer in 20 s"), "slow", True, None),
        # No cache: the read fails, and its fix never claims a cache is shown.
        (CliResult(2, "", "calendar: error: The sign-in has expired"), "failed", False, False),
        (CliResult(0, "not json", ""), "failed", False, False),
    ],
)
async def test_calendar_when_google_fails(
    answer, kind, has_cache, fix_has_cache_clause, ctx, tmp_path, fake_cli
):
    fake_cli.answers[("calendar", "agenda", "--json", "--days", "14")] = answer
    if has_cache:
        cached = {
            "updated": "2026-12-15T13:00:00-05:00",
            "events": [_cached_event()],
            "skipped": [],
        }
        write(tmp_path / "tools" / "calendar" / ".state" / "agenda.json", json.dumps(cached))

    if not has_cache:
        with pytest.raises(ToolReadError) as error:
            await calendar.CalendarProvider().view(ctx)
        assert "cache" not in (error.value.fix or "")
        assert (error.value.command is None) == (answer.stdout == "not json")
        return
    view = await calendar.CalendarProvider().view(ctx)

    assert (view["source"], view["live_error"]["kind"]) == ("cache", kind)
    assert not view["live_error"]["words"].startswith("calendar:")
    assert view["events"][0]["mine"] is None
    assert ("cache" in (view["live_error"]["fix"] or "")) == bool(fix_has_cache_clause)


def _cached_event() -> dict:
    return {
        "start": "2026-12-15T09:00:00-05:00",
        "end": None,
        "all_day": False,
        "title": "A",
        "calendar": "J",
    }


@pytest.mark.parametrize(
    ("answer", "expected", "rows", "running"),
    [
        (
            CliResult(0, "Started the mail digest.", ""),
            {"started": True},
            ["run started from this page"],
            True,
        ),
        (
            CliResult(1, "", "A mail digest or assignment check is running; not starting it."),
            {"started": False, "words": "a run is already going"},
            [],
            False,
        ),
    ],
)
async def test_digest_run_now(answer, expected, rows, running, ctx, tmp_path, fake_cli):
    fake_cli.answers[("mail-digest", "--now")] = answer
    log = ActivityLog(tmp_path / "activity")
    ctx = replace(ctx, activity=ToolActivity(log, "mail-digest"))
    CASES["mail-digest"].arrange(tmp_path, fake_cli.answers)
    provider = mail_digest.MailDigestProvider()

    assert await provider.start_run(ctx) == expected

    assert [r["text"] for r in log.read("mail-digest")[0]] == rows
    view = await provider.view(ctx)
    assert (view["running_since"] is not None) is running
    assert view["running_from_page"] is running


@pytest.mark.parametrize(
    ("end_line", "end_state", "expected"),
    [
        (
            "run done (cost 0.10 USD); summary: 'ok'",
            {"failures": 0, "needs_review": ["life/b.md"]},
            {
                "run ended: worked · $0.10",
                "review flag: life/b.md (the guard couldn't check an edit)",
            },
        ),
        (
            "mail digest run crashed; counting it as a failed run",
            {"failures": 1, "needs_review": []},
            {"run ended: failed (1 in a row)"},
        ),
    ],
)
async def test_digest_rows_only_at_a_run_end(
    end_line, end_state, expected, ctx, tmp_path, fake_cli
):
    """A run's mid-run guard save and a checker's save write no rows; only its end does."""
    log = ActivityLog(tmp_path / "activity")
    clock = [NOW]
    ctx = replace(ctx, now=lambda: clock[0], activity=ToolActivity(log, "mail-digest"))
    CASES["mail-digest"].arrange(tmp_path, fake_cli.answers)
    provider = mail_digest.MailDigestProvider()
    t = NOW.timestamp()

    def rows() -> set[str]:
        return {r["text"] for r in log.read("mail-digest")[0]}

    async def view_at(seconds: int) -> dict:
        clock[0] = NOW + timedelta(seconds=seconds)
        return await provider.view(ctx)

    await view_at(0)  # the baseline
    append_digest_log(tmp_path, log_line(t + 60, "run starting; windows {}"))
    save_digest_state(tmp_path, t + 61, failures=0, needs_review=["life/a.md", "life/b.md"])
    mid = await view_at(90)
    assert rows() == set()
    assert mid["running_since"] is not None and mid["running_from_page"] is False
    assert mid["needs_review"] == []

    append_digest_log(tmp_path, log_line(t + 120, end_line))
    save_digest_state(tmp_path, t + 125, **end_state)
    assert (await view_at(130))["running_since"] is None
    assert rows() == expected

    save_digest_state(tmp_path, t + 200, failures=end_state["failures"], needs_review=["life/c.md"])
    await view_at(210)
    assert rows() == expected


async def test_mail_change_rows_name_the_account_and_direction(ctx, tmp_path, fake_cli):
    log = ActivityLog(tmp_path / "activity")
    clock = [NOW]
    ctx = replace(ctx, now=lambda: clock[0], activity=ToolActivity(log, "mail"))
    CASES["mail"].arrange(tmp_path, fake_cli.answers)
    provider = mail.MailProvider()
    await provider.view(ctx)  # the baseline

    answers = fake_cli.answers
    for query, total in ((mail.NEW_MAIL_QUERY, 9), (mail.SENT_MAIL_QUERY, 3)):
        key = ("mail", "search", "personal", query, "--max", "20", "--paged")
        answers[key] = CliResult(0, json.dumps({"messages": [], "estimated_total": total}), "")
    accounts = json.loads(answers[("mail", "accounts", "--json")].stdout)
    accounts[1]["status"] = "offline"
    answers[("mail", "accounts", "--json")] = CliResult(0, json.dumps(accounts), "")
    clock[0] = NOW + timedelta(seconds=61)
    await provider.view(ctx)

    rows = {(r["text"], tuple(sorted(r["tags"].items()))) for r in log.read("mail")[0]}
    assert rows == {
        ("9 new in personal", (("account", "personal"), ("direction", "in"))),
        ("3 sent from personal", (("account", "personal"), ("direction", "out"))),
        ("school: needs sign-in → offline", (("account", "school"),)),
    }


def test_brief_ack_moves_the_bookmark_only_through_what_was_shown(tmp_path):
    paths = BriefPaths(tmp_path / "brief", tmp_path / "sleep.json")
    seqs = [append_entry(paths, NewEntry(kind="new", title=t), NOW).seq for t in "abc"]

    assert ack_seen(paths, seqs[1], NOW) == seqs[1]

    assert read_through(paths) == seqs[1]
    assert load_deliveries(paths)[-1].surface == "console"
    assert [e.seq for e in compose(paths, now=NOW).items] == [seqs[2]]  # the third is still new


async def test_mail_accounts_choices_are_valued_by_address(ctx, fake_cli):
    rows = [{"alias": "personal", "email": "me@x.test"}, {"alias": "old", "email": ""}]
    fake_cli.answers[("mail", "accounts", "--json")] = CliResult(0, json.dumps(rows), "")

    reply = await mail.PROVIDER.choices["accounts"](ctx)

    assert [(o["value"], o["label"]) for o in reply["options"]] == [
        ("me@x.test", "personal (me@x.test)"),
        ("old", "old"),
    ]
    assert reply["empty"] == "" and reply["missing"] == "not a mail account here"
