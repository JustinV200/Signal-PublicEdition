"""The CLI: the write-token gate on every write command, the preview, and an add/edit trip."""

import io
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from signal_scheduler.cli import CliEnv, main
from signal_scheduler.config import Settings
from signal_scheduler.store import TOKEN_ENV, ItemStore, file_lock, write_new_token

NEW_YORK = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=NEW_YORK)  # a Tuesday
ITEM = {
    "trigger": {"kind": "time", "schedule": "daily", "time": "08:00"},
    "action": {"kind": "prompt_main", "prompt": "brief me"},
    "owner": "owner",
}


def _run(state_dir: Path, argv: list[str], stdin: str = "", environ=None) -> tuple[int, str]:
    out = io.StringIO()
    env = CliEnv(
        state_dir=state_dir,
        environ=environ or {},
        stdin=io.StringIO(stdin),
        stdout=out,
        now=NOW,
        tz=NEW_YORK,
        settings=Settings(),
    )
    return main(argv, env), out.getvalue()


def _snapshot(state_dir: Path) -> dict[str, str]:
    """Every state file but the token, to show a refused write changed nothing."""
    return {
        str(path.relative_to(state_dir)): path.read_text(encoding="utf-8")
        for path in state_dir.rglob("*")
        if path.is_file() and path.name != "token" and not path.name.endswith(".lock")
    }


WRITES = [
    pytest.param(["add"], json.dumps(ITEM), id="add"),
    pytest.param(["edit", "{id}"], json.dumps({"name": "Brief"}), id="edit"),
    pytest.param(["pause", "{id}"], "", id="pause"),
    pytest.param(["resume", "{id}"], "", id="resume"),
    pytest.param(["delete", "{id}"], "", id="delete"),
    pytest.param(["run", "{id}"], "", id="run"),
    pytest.param(["run", "--item-json", "-"], json.dumps(ITEM), id="test-run"),
]


@pytest.mark.parametrize(("argv", "stdin"), WRITES)
@pytest.mark.parametrize("token_case", ["no-token", "wrong-token", "no-token-file", "right"])
def test_write_needs_the_token(tmp_path: Path, argv: list[str], stdin: str, token_case: str):
    # Made an hour earlier, so any accepted write changes the stored item's updated_at.
    item = ItemStore(tmp_path).add(ITEM, "page", NOW - timedelta(hours=1))
    token = write_new_token(tmp_path)
    if token_case == "no-token-file":
        (tmp_path / "token").unlink()
    given = {"no-token": None, "wrong-token": token + "x"}.get(token_case, token)
    environ = {TOKEN_ENV: given} if given else {}
    before = _snapshot(tmp_path)

    args = [part.replace("{id}", item["id"]) for part in argv] + ["--creator", "main"]
    code, out = _run(tmp_path, args, stdin, environ)

    if token_case == "right":
        assert code == 0, out
        assert _snapshot(tmp_path) != before
    else:
        assert code == 1
        assert out.startswith("Refused")
        assert _snapshot(tmp_path) == before


def test_preview_weekdays_at_8(tmp_path: Path) -> None:
    trigger = {
        "kind": "time",
        "schedule": "weekly",
        "time": "08:00",
        "days": ["mon", "tue", "wed", "thu", "fri"],
    }

    code, out = _run(tmp_path, ["preview", "--json"], json.dumps(trigger))

    result = json.loads(out)
    assert code == 0
    assert result["describe"] == "Weekdays at 8:00 AM"
    assert [run[:16] for run in result["next_runs"]] == [
        "2026-12-16T08:00",
        "2026-12-17T08:00",
        "2026-12-18T08:00",
    ]


@pytest.mark.parametrize(
    ("trigger", "checked"),
    [
        ({"kind": "time", "schedule": "daily", "time": "08:00"}, None),
        ({"kind": "agent_finished", "agent": "main"}, {"method": "subscribe"}),
        ({"kind": "tool_down", "tool": "mail"}, {"method": "poll", "minutes": 10}),
        ({"kind": "tool_down", "tool": "mail", "every_minutes": 2}, "trigger.every_minutes"),
    ],
    ids=["time", "subscribed", "polled", "polled-too-often"],
)
def test_preview_says_how_a_trigger_is_checked(tmp_path: Path, trigger: dict, checked) -> None:
    code, out = _run(tmp_path, ["preview", "--json"], json.dumps(trigger))

    result = json.loads(out)
    if isinstance(checked, str):  # a field error, in words
        assert code == 1 and result["errors"][checked] == "Use at least 5 minutes."
        return
    assert code == 0 and result["checked"] == checked


def test_add_and_edit_validate_and_round_trip(tmp_path: Path) -> None:
    environ = {TOKEN_ENV: write_new_token(tmp_path)}
    every = {**ITEM, "trigger": {"kind": "time", "schedule": "every", "minutes": 30}}

    code, out = _run(
        tmp_path, ["add", "--creator", "agent:m-1", "--json"], json.dumps(every), environ
    )
    item = json.loads(out)["item"]
    assert code == 0
    assert item["created_by"] == "agent:m-1"
    assert item["trigger"]["start"] == "2026-12-15T12:00"  # the repeat counts from the save

    bad_edit = json.dumps({"action": {"kind": "prompt_main", "prompt": "x" * 5000}})
    code, out = _run(
        tmp_path, ["edit", item["id"], "--creator", "page", "--json"], bad_edit, environ
    )
    assert code == 1
    assert set(json.loads(out)["errors"]) == {"action.prompt"}
    assert ItemStore(tmp_path).get(item["id"]) == item


@pytest.mark.parametrize("is_running", [True, False], ids=["running", "down"])
def test_check_prints_one_health_line(tmp_path: Path, is_running: bool) -> None:
    ItemStore(tmp_path).add(ITEM, "page", NOW)
    write_new_token(tmp_path)

    if is_running:
        # The daemon holds daemon.lock while it runs.
        with file_lock(tmp_path / "daemon.lock", wait_s=0):
            code, out = _run(tmp_path, ["check"])
    else:
        code, out = _run(tmp_path, ["check"])

    line = json.loads(out)
    if is_running:
        assert (code, line) == (0, {"words": "daemon running · 1 schedule, next Wed 08:00"})
    else:
        assert code == 1 and line["words"] == "installed, daemon not running"
        assert line["command"].endswith("scheduler daemon")
