"""`scheduler list --json`'s page fields: words, next run, last run and ended."""

import io
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from signal_scheduler.cli import CliEnv, main
from signal_scheduler.commands import TOOL_CLIS
from signal_scheduler.config import Settings
from signal_scheduler.history import append_run

NEW_YORK = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=NEW_YORK)  # a Tuesday
DAILY = {"kind": "time", "schedule": "daily", "time": "08:00"}


def _item(item_id: str, trigger: dict, **extra) -> dict:
    return {
        "id": item_id,
        "name": "",
        "owner": "owner",
        "created_by": "page",
        "paused": False,
        "trigger": trigger,
        "action": {"kind": "prompt_main", "prompt": "brief me"},
        "conditions": {},
        "limits": {},
        "cooldown_minutes": 0,
        **extra,
    }


def _run(state_dir: Path, argv: list[str], config: Path | None = None) -> dict:
    out = io.StringIO()
    env = CliEnv(
        state_dir=state_dir,
        environ={},
        stdin=io.StringIO(""),
        stdout=out,
        now=NOW,
        tz=NEW_YORK,
        settings=Settings(),
        config_file=config,
    )
    assert main(argv, env) == 0
    return json.loads(out.getvalue())


def _list(state_dir: Path, *items: dict) -> dict:
    (state_dir / "items.json").write_text(json.dumps({"items": list(items)}), encoding="utf-8")
    return {item["id"]: item for item in _run(state_dir, ["list", "--json"])["items"]}


@pytest.mark.parametrize(
    ("extra", "trigger", "expected"),
    [
        (
            {},
            DAILY,
            {
                "trigger_words": "Every day at 8:00 AM",
                "ended": None,
                "next_run": "2026-12-16T08:00:00-05:00",
            },
        ),
        ({"paused": True}, DAILY, {"next_run": None, "ended": None}),
        (
            {},
            {"kind": "time", "schedule": "once", "at": "2026-12-01T08:00"},
            {"next_run": None, "ended": "its time has passed"},
        ),
        (
            {"limits": {"end_date": "2026-12-14"}},
            DAILY,
            {"next_run": None, "ended": "its end date, 2026-12-14, has passed"},
        ),
        (
            {"limits": {"max_runs": 2}},
            DAILY,
            {"next_run": None, "ended": "it has already run its 2 times"},
        ),
        (
            {},
            {"kind": "agent_finished", "agent": "main"},
            {
                "trigger_words": "When Main finishes",
                "checked": {"method": "subscribe"},
                "next_run": None,
                "ended": None,
            },
        ),
    ],
    ids=["daily", "paused", "past-once", "end-date", "max-runs", "event"],
)
def test_list_json_adds_words_times_and_ended(tmp_path: Path, extra, trigger, expected) -> None:
    (tmp_path / "runs.json").write_text(
        json.dumps({"items": {"s-00000001": {"runs": 2}}, "recent": []}), encoding="utf-8"
    )

    item = _list(tmp_path, _item("s-00000001", trigger, **extra))["s-00000001"]

    assert {key: item[key] for key in expected} == expected


def test_list_json_last_run_is_the_newest_record(tmp_path: Path) -> None:
    link = {"kind": "agent", "id": "main-0001", "name": "Main"}
    for minutes, item_id, extra in [
        (30, "s-00000001", {}),
        (10, "s-00000001", {"link": link}),
        (20, "s-00000002", {}),
    ]:
        at = (NOW - timedelta(minutes=minutes)).isoformat()
        record = {
            "at": at,
            "item_id": item_id,
            "trigger": "x",
            "result": "ran",
            "reason": at,
            **extra,
        }
        append_run(tmp_path, record, Settings(), NOW)

    items = _list(
        tmp_path,
        _item("s-00000001", DAILY),
        _item("s-00000002", DAILY),
        _item("s-00000003", DAILY),
    )

    first = items["s-00000001"]["last_run"]
    assert first["at"] == (NOW - timedelta(minutes=10)).isoformat() and first["link"] == link
    assert "link" not in items["s-00000002"]["last_run"]
    assert items["s-00000003"]["last_run"] is None


def test_commands_list_names_the_tool_clis(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text("[commands]\n", encoding="utf-8")

    reply = _run(tmp_path, ["commands", "list", "--json"], config)

    assert reply["tool_clis"] == sorted(TOOL_CLIS)


@pytest.mark.parametrize(
    ("followed_name", "expected"),
    [
        ("Morning brief", 'When "Morning brief" finishes'),
        ("", "When schedule s-00000001 finishes"),
    ],
    ids=["named", "unnamed"],
)
def test_chain_words_name_the_followed_schedule(tmp_path: Path, followed_name, expected) -> None:
    chain = {"kind": "item_done", "item": "s-00000001", "when": "finishes"}

    listed = _list(
        tmp_path, _item("s-00000001", DAILY, name=followed_name), _item("s-00000002", chain)
    )

    assert listed["s-00000002"]["trigger_words"] == expected
