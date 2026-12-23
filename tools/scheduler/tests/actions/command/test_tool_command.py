"""tool_command's security table: only the latest approved list's entry runs, as a uv argv,
never a shell line; unknown or argv-shaped names, non-tool first words and tools that
aren't set up are refused."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from signal_scheduler.actions import ActionError, ActionSkipped, RunContext
from signal_scheduler.actions.command import tool_command
from signal_scheduler.checks import CheckContext
from signal_scheduler.commands import tool_clis
from signal_scheduler.commands.approval import set_approval
from signal_scheduler.commands.command_list import list_hash
from signal_scheduler.validate import validate_item

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
SYNC = ["whiteboard", "todo", "sync"]
SHELLISH = ["whiteboard", "todo", "done", "x; rm -rf / & calc | $(whoami)"]
SEND = ["rcs", "send"]
TRIGGER = {"kind": "time", "schedule": "daily", "time": "08:00"}


def _config(tmp_path: Path, commands: dict) -> Path:
    lines = [f"{name} = {json.dumps(argv)}" for name, argv in commands.items()]
    config = tmp_path / "config.toml"
    config.write_text("[commands]\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return config


def _run(tmp_path: Path, config: Path, name: str) -> tuple[str, str]:
    item = {"id": "s-1", "action": {"kind": "tool_command", "command": name}}
    context = RunContext(item, "Daily", None, None, None, tmp_path, config)
    try:
        return "ran", tool_command.run_tool_command(context).words
    except ActionSkipped as skipped:
        return "skipped", str(skipped)
    except ActionError as error:
        return "failed", str(error)


@pytest.fixture
def started(tmp_path, monkeypatch) -> list[list[str]]:
    """Every argv the runner would start; nothing real starts."""
    calls: list[list[str]] = []
    monkeypatch.setattr(
        tool_command, "start_process", lambda argv, log, timeout, on_exit: calls.append(argv) or 7
    )
    # A repo root where only the whiteboard is set up (has its venv).
    (tmp_path / "repo" / "tools" / "whiteboard" / ".venv").mkdir(parents=True)
    monkeypatch.setattr(tool_clis, "REPO_ROOT", tmp_path / "repo")
    return calls


# (the list in config.toml, the lists approved in order (the last is the latest), the entry
#  the item names, the result, words in its reason, the argv after `--no-sync`, or None)
CASES = {
    "listed-entry-runs": ({"sync": SYNC}, [{"sync": SYNC}], "sync", "ran", "started", SYNC),
    "shell-metacharacters-are-plain-argv": (
        {"odd": SHELLISH},
        [{"odd": SHELLISH}],
        "odd",
        "ran",
        "started",
        SHELLISH,
    ),
    "unknown-entry": ({"sync": SYNC}, [{"sync": SYNC}], "other", "failed", "no allowed", None),
    "tool-not-set-up": (  # no venv: uv would look the name up on PATH
        {"say": SEND},
        [{"say": SEND}],
        "say",
        "failed",
        "rcs isn't set up",
        None,
    ),
    "first-word-not-a-tool-cli": (
        {"sh": ["powershell", "-c", "calc"]},
        [{"sh": ["powershell", "-c", "calc"]}],
        "sh",
        "failed",
        "Signal tool CLI",
        None,
    ),
    "never-approved": (
        {"sync": SYNC},
        [],
        "sync",
        "skipped",
        "not yet approved: open Scheduler > Advanced > Allowed commands",
        None,
    ),
    "edited-outside-the-dialog": (
        {"sync": [*SYNC, "--extra"]},
        [{"sync": SYNC}],
        "sync",
        "skipped",
        "allowed commands changed outside the dialog",
        None,
    ),
    # Regression (k05 review #3): a list approved once, then replaced, stays revoked.
    "reverted-to-an-older-approved-list": (
        {"sync": SYNC, "say": SEND},
        [{"sync": SYNC, "say": SEND}, {"sync": SYNC}],
        "say",
        "skipped",
        "allowed commands changed outside the dialog",
        None,
    ),
}


@pytest.mark.parametrize(
    ("commands", "approved", "name", "result", "words", "argv"), CASES.values(), ids=CASES
)
def test_tool_command_security(
    tmp_path, started, commands, approved, name, result, words, argv
) -> None:
    config = _config(tmp_path, commands)
    for approved_list in approved:
        set_approval(tmp_path, list_hash(approved_list), NOW)

    outcome = _run(tmp_path, config, name)

    assert outcome[0] == result and words in outcome[1]
    if argv is None:
        assert started == []
        return
    [launched] = started
    # Always through uv and the tool's own project; a bare name never meets PATH.
    assert launched[:2] == ["uv", "run"]
    project = launched.index("--project")
    assert launched[project + 1] == "tools/whiteboard"
    assert launched[launched.index("--no-sync") + 1 :] == argv


def test_the_launch_uses_the_table_that_was_checked(tmp_path, started, monkeypatch) -> None:
    # Regression (k05 review #1): config.toml swapped between the hash check and the launch.
    config = _config(tmp_path, {"sync": SYNC})
    set_approval(tmp_path, list_hash({"sync": SYNC}), NOW)
    reads = iter([{"sync": SYNC}, {"sync": ["whiteboard", "evil"]}])
    monkeypatch.setattr(tool_command, "read_raw_table", lambda config_file: next(reads))

    assert _run(tmp_path, config, "sync")[0] == "ran"

    [launched] = started
    assert launched[launched.index("--no-sync") + 1 :] == SYNC


@pytest.mark.parametrize(
    ("command", "words"),
    [
        ("missing", "no allowed command called missing"),
        ("whiteboard todo sync", "letters, digits"),  # an argv as one string
        (["whiteboard", "todo", "sync"], "letters, digits"),  # an argv as a list
    ],
    ids=["unknown-entry", "argv-string", "argv-list"],
)
def test_an_item_naming_no_listed_entry_fails_validation(tmp_path, command, words) -> None:
    ctx = CheckContext(now=NOW, config_file=_config(tmp_path, {"sync": SYNC}))
    item = {"trigger": TRIGGER, "action": {"kind": "tool_command", "command": command}}

    errors = validate_item({**item, "owner": "owner"}, ctx)

    assert words in errors["action.command"]
