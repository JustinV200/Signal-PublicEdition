"""The trading desk provider: books merged with the check, cached, allowlisted and diffed."""

import json

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk.trading_desk import PROVIDER, provider
from signal_console.server.tool_pages.desk.trading_desk.diff import record_changes
from signal_console.server.tool_pages.frame import CliResult

CHECK = ("trading-desk", "check")
BOOKS = ("books", "--json")
STATS = ("stats", "--json")


def _book(**extra):
    return {
        "name": "swing",
        "mode": "PAPER",
        "preset": "balanced",
        "paused": False,
        "halted": False,
        "last_cycle": "2026-12-15T14:02:00-05:00",
        "last_trigger": "news",
        "last_error": None,
        "equity": "10312.40",
        "day_open_equity": "10000.00",
        "pnl": "312.40",
        "pnl_pct": "3.12",
        "buying_power": "24110.00",
        "positions": [{"symbol": "AAPL", "side": "long", "qty": "10", "stop": None, "secret": "x"}],
        **extra,
    }


def _up(*books):
    return {"source": "daemon", "usage_out": False, "stale_sources": [], "books": list(books)}


def _check(words="running, 1 book", daemon="up", **extra):
    return json.dumps({"words": words, "fix": None, "command": None, "daemon": daemon, **extra})


@pytest.fixture
def cli(monkeypatch):
    PROVIDER.forget_books()
    PROVIDER._last = None  # each test starts from a first read
    return FakeCli(monkeypatch, provider)


async def test_view_merges_check_and_books_and_caches_books(cli, ctx):
    cli.answer(CHECK, _check())
    cli.answer(BOOKS, json.dumps(_up(_book(key_id="KEYID1"))))

    view = await PROVIDER.view(ctx)
    await PROVIDER.view(ctx)

    assert view["source"] == "daemon"
    assert view["check"]["daemon"] == "up"
    assert "key_id" not in view["books"][0]
    assert view["books"][0]["positions"] == [
        {"symbol": "AAPL", "side": "long", "qty": "10", "stop": None}
    ]
    # `check` is held a minute too, so the two reads ran it once.
    assert (cli.count(CHECK), cli.count(BOOKS)) == (1, 1)
    PROVIDER.forget_books()
    await PROVIDER.view(ctx)
    assert cli.count(BOOKS) == 2


async def test_position_reasoning_keys_are_kept_and_cleaned(cli, ctx):
    held = {
        "symbol": "AAPL",
        "reason_line": "Catalyst: x‮ · Why: y",
        "rationale": "r" * 2000,
        "probability": 0.7,
        "reasoning_by": "summarised",
        "nested": {"a": 1},
        "secret": "k",
    }
    cli.answer(CHECK, _check())
    cli.answer(BOOKS, json.dumps(_up(_book(positions=[held]))))

    position = (await PROVIDER.view(ctx))["books"][0]["positions"][0]

    assert position["reason_line"] == "Catalyst: x · Why: y"
    assert len(position["rationale"]) == 1600
    assert position["probability"] == 0.7
    assert "nested" not in position
    assert "secret" not in position


@pytest.mark.parametrize("words", ["config error", "migrations failed"])
async def test_view_raises_when_the_tool_is_broken(cli, ctx, words):
    cli.answer(CHECK, json.dumps({"words": words, "fix": "Fix it.", "command": "do x"}), code=1)

    with pytest.raises(ToolReadError) as raised:
        await PROVIDER.view(ctx)

    assert (raised.value.words, raised.value.fix, raised.value.command) == (
        words,
        "Fix it.",
        "do x",
    )
    assert cli.count(BOOKS) == 0


async def test_view_when_the_daemon_is_down_shows_config_books(cli, ctx):
    words = "installed, 1 book, daemon not running"
    cli.answer(CHECK, _check(words, "down", command="trading-desk run"), code=1)
    row = {"name": "swing", "mode": "PAPER", "preset": "x", "pot": "10000", "set_aside": "2000"}
    cli.answer(BOOKS, json.dumps({"source": "config", "books": [{**row, "api_key": "K"}]}))

    view = await PROVIDER.view(ctx)

    assert view["source"] == "config" and view["usage_out"] is False
    assert view["books"] == [row]
    assert view["check"]["words"] == words and view["check"]["command"] == "trading-desk run"


def _view(daemon="up", source="daemon", usage=False, **book):
    return {
        "check": {"daemon": daemon},
        "source": source,
        "usage_out": usage,
        "books": [{"name": "swing", "paused": False, "halted": False, "last_error": None, **book}],
    }


@pytest.mark.parametrize(
    ("old", "new", "texts"),
    [
        (_view(), _view(halted=True), ["swing halted (drawdown limit)"]),
        (_view(), _view(paused=True), ["swing paused"]),
        (_view(paused=True), _view(), ["swing resumed"]),
        (_view(), _view(usage=True), ["usage out: open trades follow their usage-out actions"]),
        (_view(usage=True), _view(), ["usage out ended"]),
        (_view(), _view("down", "config"), ["daemon down"]),
        (_view(last_error="boom"), _view(), ["swing: last error cleared"]),
        (_view(), _view(), []),
    ],
)
def test_activity_rows(ctx, rows, old, new, texts):
    record_changes(ctx.activity, old, new)

    assert rows() == texts


async def test_a_pause_made_here_writes_no_second_row(cli, ctx, rows):
    cli.answer(CHECK, _check())
    cli.answer(BOOKS, json.dumps(_up(_book(paused=True))))
    PROVIDER._last = {**_view(), "books": [_book()]}

    PROVIDER.forget_books({"swing": True})
    await PROVIDER.view(ctx)

    assert rows() == []


async def test_advanced_keeps_files_when_stats_fail(cli, ctx):
    cli.answer(STATS, json.dumps({"error": "can't read desk.db: locked"}), code=1)
    state = ctx.repo_root / "tools/trading-desk/.state"
    (state / "backups").mkdir(parents=True)
    (state / "backups" / "desk-2026-12-14.db").write_text("x")
    (state / "desk.db").write_text("x")

    data = await PROVIDER.advanced(ctx)

    assert data["stats"] is None and data["stats_error"] == "can't read desk.db: locked"
    assert {f["label"]: f["exists"] for f in data["files"]} == {
        "Database": True,
        "Backups": True,
        "Plans": False,
        "Daemon log": False,
    }
    assert data["files"][1]["modified"] is not None


async def test_stats_rows_keep_only_the_keys_the_page_reads(cli, ctx):
    row = {"book": "a", "source": "news", "open": 1, "closed": 3, "scored": 2, "wins": 1}
    cli.answer(
        STATS, json.dumps({"rows": [{**row, "pnl_cents": 200, "api_key": "K"}], "words": None})
    )

    data = await PROVIDER.advanced(ctx)

    assert data["stats"]["rows"] == [{**row, "pnl_cents": 200}]


async def test_a_raced_read_keeps_the_replys_paused_flag_when_the_last_view_had_none(
    cli, ctx, monkeypatch
):
    cli.answer(CHECK, _check())
    PROVIDER._last = {
        **_view(),
        "books": [{k: v for k, v in _book().items() if k != "paused"}],
    }

    async def run(argv, cwd=None, timeout_s=None):
        if tuple(argv[-2:]) != BOOKS:
            return await cli._run(argv)
        PROVIDER.forget_books()  # every try races, so the read isn't fresh
        return CliResult(0, json.dumps(_up(_book(paused=True))), "")

    monkeypatch.setattr(provider, "run_tool_cli", run)

    view = await PROVIDER.view(ctx)

    assert view["books"][0]["paused"] is True


@pytest.mark.parametrize(("every_read_races", "reads_after_two_views"), [(False, 3), (True, 7)])
async def test_a_pause_during_a_books_read_is_not_undone_by_its_stale_reply(
    cli, ctx, rows, monkeypatch, every_read_races, reads_after_two_views
):
    cli.answer(CHECK, _check())
    reads = []

    async def run(argv, cwd=None, timeout_s=None):
        if tuple(argv[-2:]) != BOOKS:
            return await cli._run(argv)
        reads.append(argv)
        number = len(reads)
        # Read 1 is the baseline. Later reads are the poll under test: the page's pause
        # finishes while they run, so they return pre-pause data (paused False). Without a
        # race the third read is fresh (paused True).
        if number > 1 and (every_read_races or number == 2):
            PROVIDER.forget_books({"swing": True})
        return CliResult(0, json.dumps(_up(_book(paused=number > 2 and not every_read_races))), "")

    monkeypatch.setattr(provider, "run_tool_cli", run)
    await PROVIDER.view(ctx)  # baseline: swing trading
    PROVIDER.forget_books()

    view = await PROVIDER.view(ctx)

    assert view["books"][0]["paused"] is True
    assert rows() == []
    await PROVIDER.view(ctx)  # one race: served from the fresh read's cache; else read again
    assert len(reads) == reads_after_two_views
    assert rows() == []
