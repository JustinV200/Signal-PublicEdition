"""The outside trigger table: with fake CLIs, each kind fires once on a change and never on
its baseline or on the same state seen again; and the threshold runs only an approved list."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from support.room_feed import room_page, room_row

from signal_scheduler.checks import CheckContext
from signal_scheduler.client import ToolResult
from signal_scheduler.commands import tool_clis
from signal_scheduler.commands.approval import set_approval
from signal_scheduler.commands.command_list import list_hash
from signal_scheduler.triggers import trigger_kind
from signal_scheduler.triggers.world import POLLERS, WorldError
from signal_scheduler.triggers.world.kinds import files
from signal_scheduler.validate import validate_trigger

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
STEP = timedelta(minutes=10)
COMMANDS = {"usage-show": ["usage", "show"]}


def _mail(*senders: tuple[str, str]) -> str:
    wrap = "<untrusted_email_content>{}</untrusted_email_content>"
    rows = [{"id": mid, "from": wrap.format(who), "subject": "hi"} for mid, who in senders]
    return json.dumps(rows)


def _sms(key: str, rows: list[dict]) -> str:
    body = json.dumps({key: rows}).replace("<", "\\u003c")
    return f"Texts as JSON.\n<untrusted_sms_content>{body}</untrusted_sms_content>"


def _hit(mid: str, name: str, is_me: bool = False) -> dict:
    return {"message_id": mid, "conversation_name": name, "is_me": is_me, "text": "pickup?"}


def _agenda(minutes_away: int) -> str:
    start = (NOW + timedelta(minutes=minutes_away)).isoformat()
    event = {"id": "e1", "start": start, "all_day": False, "title": "Standup"}
    return json.dumps({"events": [event]})


def _pr(state: str) -> str:
    return json.dumps({"state": state, "reviewDecision": "", "title": "Fix", "url": "u"})


def _run(status: str, conclusion: str) -> str:
    return json.dumps([{"databaseId": 1, "status": status, "conclusion": conclusion}])


# (trigger, the fake outputs before the change and after it, the fired event's title)
CASES = {
    "mail": (
        {"kind": "mail", "account": "personal", "query": "is:unread"},
        {"mail search": _mail(("m1", "Old <o@x.com>"))},
        {"mail search": _mail(("m2", "Bob Smith <bob@x.com>"), ("m1", "Old <o@x.com>"))},
        "New mail from Bob Smith",
    ),
    "text-words": (
        {"kind": "text", "words": "pickup", "contact": "Mom"},
        {"rcs search": _sms("matches", [_hit("t1", "Mom"), _hit("t0", "Bob")])},
        {"rcs search": _sms("matches", [_hit("t3", "Mom", is_me=True), _hit("t2", "Mom")])},
        "New text from Mom",
    ),
    "text-contact": (
        {"kind": "text", "contact": "Mom"},
        {
            "rcs conversations": _sms("conversations", [{"id": "c9", "name": "Mom"}]),
            "rcs read": _sms("messages", [{"id": "t1", "sender": "Mom", "is_me": False}]),
        },
        {
            "rcs conversations": _sms("conversations", [{"id": "c9", "name": "Mom"}]),
            "rcs read": _sms("messages", [{"id": "t2", "sender": "Mom", "is_me": False}]),
        },
        "New text from Mom",
    ),
    "room": (
        {"kind": "room_message"},
        {"rooms events": room_page([], "0000000a-1")},
        {"rooms events": room_page([room_row("ship it")], "0000000a-2")},
        "New room message from Bob (K7Q4-MZ2A)",
    ),
    "calendar": (
        {"kind": "calendar", "minutes_before": 15},
        {"calendar agenda": _agenda(120)},
        {"calendar agenda": _agenda(35)},  # 15 minutes away at the third check
        "In 15 minutes or less: Standup",
    ),
    "pr": (
        {"kind": "github", "repo": "owner/project", "pr": 42},
        {"gh pr": _pr("OPEN")},
        {"gh pr": _pr("MERGED")},
        "PR #42 in owner/project: merged",
    ),
    "ci": (
        {"kind": "github", "repo": "owner/project", "branch": "main"},
        {"gh run": _run("in_progress", "")},
        {"gh run": _run("completed", "failure")},
        "CI on main in owner/project: failure (run 1)",
    ),
    "file": (
        {"kind": "file", "path": "notes.txt"},
        {},
        {"file": "now it exists"},
        "A watched file appeared: notes.txt",
    ),
    "threshold": (
        {"kind": "threshold", "command": "usage-show", "field": "five_hour.pct", "above": 80},
        {"command": json.dumps({"five_hour": {"pct": 50}})},
        {"command": json.dumps({"five_hour": {"pct": 85}})},
        "five_hour.pct from usage-show goes above 80: now 85",
    ),
    "web": (
        {"kind": "web", "url": "https://example.com/status"},
        {"web": "<p>All good</p><script>x=1</script>"},
        {"web": "<p>Outage</p>"},
        "A watched page changed: example.com",
    ),
}


class FakeWorld:
    """Fake CLIs, files, commands and web, answering with the current phase's outputs."""

    def __init__(self, tmp_path: Path, outputs: dict[str, str]) -> None:
        self.tmp_path = tmp_path
        self.outputs = outputs

    def run_tool(self, tool: str, args: list[str]) -> ToolResult:
        output = self.outputs[f"{tool} {args[0]}"]
        # Like the real feed, nothing comes after the newest cursor.
        since = next((arg.removeprefix("--since=") for arg in args if "--since=" in arg), None)
        if since and f'"cursor": "{since}"' in output:
            output = room_page([], since)
        return ToolResult(0, output, "")

    def run_gh(self, args: list[str]) -> ToolResult:
        return ToolResult(0, self.outputs[f"gh {args[0]}"], "")

    def run_command(self, argv: list[str]) -> ToolResult:
        assert argv[:2] == ["uv", "run"] and argv[-2:] == ["usage", "show"]
        return ToolResult(0, self.outputs["command"], "")

    def apply_files(self) -> None:
        notes = self.tmp_path / "notes.txt"
        if "file" in self.outputs and not notes.exists():
            notes.write_text(self.outputs["file"], encoding="utf-8")


@pytest.fixture
def approved_commands(tmp_path, monkeypatch) -> Path:
    """config.toml listing usage-show, approved as it stands, with usage set up."""
    config = tmp_path / "config.toml"
    config.write_text('[commands]\nusage-show = ["usage", "show"]\n', encoding="utf-8")
    set_approval(tmp_path, list_hash(COMMANDS), NOW)
    (tmp_path / "repo" / "tools" / "usage" / ".venv").mkdir(parents=True)
    monkeypatch.setattr(tool_clis, "REPO_ROOT", tmp_path / "repo")
    return config


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_each_trigger_fires_once_on_a_change(
    case, tmp_path, monkeypatch, make_sources, make_net, make_page, approved_commands
) -> None:
    trigger, before, after, title = case
    monkeypatch.setattr(files, "default_roots", lambda: (tmp_path,))
    if trigger["kind"] == "file":
        trigger = {**trigger, "path": str(tmp_path / "notes.txt")}
    context = CheckContext(now=NOW, config_file=approved_commands)
    assert validate_trigger(trigger, context) == {}
    assert trigger_kind(trigger["kind"]).checked(trigger) == {"method": "poll", "minutes": 10}
    world = FakeWorld(tmp_path, before)
    memory, fired = None, []
    for step, outputs in enumerate([before, before, after, after]):
        world.outputs = outputs
        world.apply_files()
        net, _ = make_net({"example.com/status": make_page(outputs.get("web", ""))})
        sources = make_sources(
            now=NOW + step * STEP,
            run_tool=world.run_tool,
            run_gh=world.run_gh,
            run_command=world.run_command,
            web=net,
            config_file=approved_commands,
        )
        memory, event = POLLERS[trigger["kind"]](trigger, memory, sources)
        fired.append(event.title if event else None)
    assert fired == [None, None, title, None]


@pytest.mark.parametrize(
    ("approved", "words"),
    [(None, "not yet approved"), ({"other": ["usage", "show"]}, "changed outside the dialog")],
    ids=["never-approved", "changed-outside-the-dialog"],
)
def test_a_threshold_runs_only_an_approved_list(
    approved, words, tmp_path, make_sources, approved_commands
) -> None:
    (tmp_path / "commands.approved").unlink()
    if approved:
        set_approval(tmp_path, list_hash(approved), NOW)
    trigger = {"kind": "threshold", "command": "usage-show", "field": "pct", "below": 5}
    with pytest.raises(WorldError, match=words):
        POLLERS["threshold"](trigger, None, make_sources(config_file=approved_commands))
