"""`setup autostart <tool> set --when` writes the tool's settings file, then re-registers.

Fakes only: a tmp checkout holding copies of the tools' schedule files, a fake Scheduler,
and a patched register step, so no PowerShell runs and no real task changes.
"""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from signal_setup import platforms, registry, settings
from signal_setup.autostart import owner
from signal_setup.autostart.edit import set_when
from signal_setup.autostart.scheduler import AutostartRefused, TaskState
from tests.autostart.test_autostart import FakeScheduler

REPO = Path(__file__).resolve().parents[4]
FILES = {
    "mail-digest": ("tools/mail-digest/schedule.psd1", "Signal mail digest", "RunTimes"),
    "calendar": (
        "tools/calendar/schedule/schedule.psd1",
        "Signal calendar agenda cache",
        "IntervalMinutes",
    ),
}


def _setup(tmp_path: Path, monkeypatch, tool: str, *, enabled: bool, registered: bool | None):
    """A tmp checkout with the tool's schedule file, a fake scheduler and a fake register step."""
    rel, task, key = FILES[tool]
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / rel, tmp_path / rel)
    when = (
        {"kind": "daily", "times": ["07:00"]}
        if tool == "mail-digest"
        else {"kind": "interval", "minutes": 10}
    )
    scheduler = FakeScheduler({task: TaskState(enabled, False, when=when)})
    steps: list[str] = []

    def register(root, entry):
        steps.append(entry.step)
        if registered is None:  # the step itself blows up
            raise OSError("powershell vanished")
        return registered

    monkeypatch.setattr(owner, "register_task", register)
    monkeypatch.setattr(platforms, "current", lambda: platforms.WINDOWS)
    setting = settings.find(tmp_path, settings.load(tool), key)
    return scheduler, steps, lambda: settings.current(tmp_path, setting)


@pytest.mark.parametrize(
    ("tool", "when", "expect", "enabled"),
    [
        ("mail-digest", "08:15,19:00", ["08:15", "19:00"], True),
        ("calendar", "30min", 30, True),
        ("mail-digest", "09:00", ["09:00"], False),  # a paused task stays paused
    ],
)
def test_set_when_writes_the_tool_setting(
    tmp_path, monkeypatch, capsys, tool, when, expect, enabled
):
    scheduler, steps, read = _setup(tmp_path, monkeypatch, tool, enabled=enabled, registered=True)
    assert set_when(tmp_path, tool, when, scheduler) == 0
    assert read() == expect
    assert steps == ["schedule"]
    assert ("disable" in scheduler.calls) is (not enabled)
    assert "Changed" in json.loads(capsys.readouterr().out)["messages"][0]


@pytest.mark.parametrize(
    ("tool", "when", "registered", "contract", "error", "words", "unchanged"),
    [
        ("mail-digest", "08:15", False, False, RuntimeError, "saved nothing", ["07:00"]),
        ("mail-digest", "08:15", None, False, RuntimeError, "powershell vanished", ["07:00"]),
        (
            "mail-digest",
            "08:15",
            True,
            True,
            AutostartRefused,
            "keeps its own run times",
            ["07:00"],
        ),
        ("calendar", "0min", True, False, AutostartRefused, "5 to 1440", 10),
    ],
)
def test_set_when_restores_and_refuses(
    tmp_path, monkeypatch, tool, when, registered, contract, error, words, unchanged
):
    scheduler, _, read = _setup(tmp_path, monkeypatch, tool, enabled=True, registered=registered)
    if contract:  # a tool that keeps its own schedules
        real = registry.by_id(tool)
        monkeypatch.setattr(registry, "by_id", lambda _id: replace(real, schedules=True))
    file = tmp_path / FILES[tool][0]
    before = file.read_bytes()
    with pytest.raises(error, match=words):
        set_when(tmp_path, tool, when, scheduler)
    assert read() == unchanged
    assert file.read_bytes() == before  # byte for byte
