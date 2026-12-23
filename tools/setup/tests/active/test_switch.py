"""`setup active`: a tool's Active switch, off and back on, against temp config files.

A fake scheduler stands in for Task Scheduler, and the repo root is tmp_path set up by
hand (conftest's by_hand), so no test touches a real task or the real .claude/ settings.
"""

import json
from pathlib import Path

import pytest

from signal_setup import active, health, progress, registry
from signal_setup.active.switch import Request, switch
from signal_setup.autostart.scheduler import TaskState
from signal_setup.cli import agent
from signal_setup.cli import main as cli_main
from signal_setup.wiring.toggle import DISABLED_KEY
from signal_setup.wiring.writers import ENABLED_KEY
from tests.conftest import write_tool_skill

CHAMBER_TASK = "Signal analysis-chamber daemon"


class FakeScheduler:
    """Task states in a dict, and every change as (verb, task name), in order."""

    def __init__(self, states: dict[str, TaskState]) -> None:
        self.tasks, self.calls = dict(states), []

    def states(self) -> dict[str, TaskState]:
        return dict(self.tasks)

    def command_lines(self) -> list[str]:
        return []

    def _set(self, verb: str, name: str, enabled: bool, running: bool) -> None:
        self.calls.append((verb, name))
        self.tasks[name] = TaskState(enabled, running)

    def enable(self, name: str) -> None:
        self._set("enable", name, True, self.tasks[name].running)

    def disable(self, name: str) -> None:
        self._set("disable", name, False, self.tasks[name].running)

    def start(self, name: str) -> None:
        self._set("start", name, self.tasks[name].enabled, True)

    def stop(self, name: str) -> None:
        self._set("stop", name, self.tasks[name].enabled, False)


def _set_up(root: Path, *tool_ids: str) -> None:
    """Record every required step of each tool done."""
    data = progress.load(root)
    for tool_id in tool_ids:
        for step in registry.by_id(tool_id).steps:
            if not step.optional:
                progress.set_step(data, tool_id, step.id, progress.DONE)
    progress.save(root, data)


def _hook_args(settings: dict) -> set[str]:
    """Every argument of every hook in a settings object."""
    return {
        arg
        for groups in settings.get("hooks", {}).values()
        for group in groups
        for hook in group["hooks"]
        for arg in hook.get("args", [])
    }


RUNNING, OWNER_OFF = TaskState(True, True), TaskState(False, False)
CHAMBER_OFF = [("disable", CHAMBER_TASK), ("stop", CHAMBER_TASK)]


@pytest.mark.parametrize(
    ("tool_id", "servers", "hook_module", "chamber_task", "task_calls"),
    [
        # units and an MCP server: its daemon stops off and starts again on
        (
            "analysis-chamber",
            ["analysis-chamber"],
            None,
            RUNNING,
            (CHAMBER_OFF, [("enable", CHAMBER_TASK), ("start", CHAMBER_TASK)]),
        ),
        # its task the owner had turned off (`setup autostart`): on leaves it off
        ("analysis-chamber", ["analysis-chamber"], None, OWNER_OFF, (CHAMBER_OFF, [])),
        ("sleepmode", ["sleepmode"], None, RUNNING, ([], [])),  # MCP only
        ("contextmeter", [], "contextmeter.hook", RUNNING, ([], [])),  # hooks only
    ],
)
def test_off_and_on_again(
    tmp_path: Path,
    machine,
    by_hand,
    capsys,
    tool_id,
    servers,
    hook_module,
    chamber_task,
    task_calls,
) -> None:
    _set_up(tmp_path, "analysis-chamber", "sleepmode", "contextmeter", "rcs")
    assert agent.wire(tmp_path, True) == 0
    # rcs's server now comes from .mcp.example.json like the others: nothing to note.
    assert json.loads(capsys.readouterr().out)["notes"] == []
    # The owner approved sleepmode by hand too: off must take that copy out as well.
    mcp_file, settings_file = by_hand.files
    assert "rcs" in json.loads(mcp_file.read_text())["mcpServers"]
    settings = json.loads(settings_file.read_text())
    assert "rcs" in settings[ENABLED_KEY]
    settings[ENABLED_KEY].append("sleepmode")
    settings_file.write_text(json.dumps(settings))
    wired_mcp, wired_settings = by_hand.config()
    scheduler = FakeScheduler({CHAMBER_TASK: chamber_task})

    outcome = switch(tmp_path, Request(tool_id, turn_on=False), scheduler)
    # A later `setup wire` keeps it off.
    assert agent.wire(tmp_path, True) == 0

    assert outcome.switched == [tool_id] and not outcome.active
    assert active.inactive_tools(tmp_path) == {tool_id}
    rows = {row["id"]: row["active"] for row in health.health_rows(tmp_path)}
    assert rows[tool_id] is False and rows["console"] is True  # `setup status --json`
    assert scheduler.calls == task_calls[0]
    mcp, settings = by_hand.config()
    for server in servers:
        assert server not in settings[ENABLED_KEY] and server in settings[DISABLED_KEY]
        assert server not in mcp["mcpServers"]  # setup added it, so it comes out
    assert hook_module is None or hook_module not in _hook_args(settings)
    # The other tools and the owner's own entries are untouched.
    assert mcp["mcpServers"].keys() == wired_mcp["mcpServers"].keys() - set(servers)
    assert settings["model"] == "opus" and "other" in settings[ENABLED_KEY]

    scheduler.calls.clear()
    switch(tmp_path, Request(tool_id, turn_on=True), scheduler)

    assert active.inactive_tools(tmp_path) == frozenset()
    assert scheduler.calls == task_calls[1]
    mcp, settings = by_hand.config()
    assert mcp == wired_mcp
    assert not settings.get(DISABLED_KEY)
    # Back as they were; what came back sits at the end of its list.
    assert settings["hooks"] == wired_settings["hooks"]
    assert set(settings[ENABLED_KEY]) == set(wired_settings[ENABLED_KEY])
    assert sorted(settings["permissions"]["allow"]) == sorted(
        wired_settings["permissions"]["allow"]
    )


def test_off_takes_the_tool_skill_out_and_on_puts_it_back(
    tmp_path: Path, machine, by_hand, user_skills
) -> None:
    write_tool_skill(tmp_path)
    _set_up(tmp_path, "whiteboard")
    assert agent.wire(tmp_path, True) == 0
    installed = user_skills / "whiteboard-design" / "SKILL.md"
    text = installed.read_text("utf-8")
    scheduler = FakeScheduler({})

    switch(tmp_path, Request("whiteboard", turn_on=False), scheduler)
    assert not installed.parent.exists()

    switch(tmp_path, Request("whiteboard", turn_on=True), scheduler)
    assert installed.read_text("utf-8") == text


def test_needs_and_dependents_block_unless_taken_along(tmp_path: Path, machine, by_hand) -> None:
    _set_up(tmp_path, "vault", "browser")
    assert agent.wire(tmp_path, True) == 0
    scheduler = FakeScheduler({})
    before = by_hand.config()

    blocked = switch(tmp_path, Request("vault", turn_on=False), scheduler)

    assert blocked.blocked_by == ["browser"] and blocked.active and not blocked.switched
    assert by_hand.config() == before and active.inactive_tools(tmp_path) == frozenset()

    along = switch(tmp_path, Request("vault", turn_on=False, with_dependents=True), scheduler)
    assert along.switched == ["vault", "browser"]
    assert active.inactive_tools(tmp_path) == {"vault", "browser"}

    # On for browser while vault is off: blocked, then both on with --with-needs.
    assert switch(tmp_path, Request("browser", turn_on=True), scheduler).blocked_by == ["vault"]
    switch(tmp_path, Request("browser", turn_on=True, with_needs=True), scheduler)
    assert active.inactive_tools(tmp_path) == frozenset()
    assert by_hand.config()[0] == before[0]


@pytest.mark.parametrize(
    ("tool_id", "state"),
    [
        ("console", "off"),
        ("console", "on"),
        ("setup", "off"),
        ("publish", "off"),
        ("phone-app", "on"),
        ("sessions", "off"),
    ],
)
def test_unswitchable_tools_are_refused_with_the_reason(
    tmp_path: Path, monkeypatch, tool_id, state, capsys
) -> None:
    monkeypatch.setattr(cli_main, "REPO_ROOT", tmp_path)
    assert cli_main.main(["active", tool_id, state]) == 2
    assert tool_id in capsys.readouterr().err


def test_a_found_tool_with_a_skipped_record_can_be_switched_off(
    tmp_path: Path, machine, by_hand
) -> None:
    # copytone: skipped in the record, but its files exist and its check passes (machine).
    skill = tmp_path / ".claude" / "skills" / "copytone-alex"
    (skill / "samples").mkdir(parents=True)
    (skill / "SKILL.md").write_text("x")
    (skill / "samples" / "a.md").write_text("x")
    data = progress.load(tmp_path)
    progress.set_skipped(data, "copytone")
    progress.save(tmp_path, data)

    outcome = switch(tmp_path, Request("copytone", turn_on=False), FakeScheduler({}))

    assert outcome.switched == ["copytone"] and not outcome.active
    # Switching is deliberate: the found record replaced the skip.
    assert not progress.load(tmp_path)["tools"]["copytone"]["skipped"]
