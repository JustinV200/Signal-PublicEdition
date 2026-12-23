"""The setup-task routes: pause, resume, remove and retime Signal's own scheduled tasks."""

import json
import sys
from pathlib import Path

import pytest

from signal_console.server.tool_pages import frame

FAKE_SETUP = str(Path(__file__).parents[3] / "fakes" / "fake_setup_switches.py")
DAILY = {"kind": "daily", "times": ["07:00"]}
TASKS = [
    {"tool": "mail-digest", "task": "Signal mail digest", "state": "on", "when": DAILY},
    {"tool": "console", "task": "Signal console", "state": "on", "protected": "the page needs it"},
    {"tool": "whiteboard", "task": "Signal whiteboard", "state": "missing"},
]
DONE = {"tool": "mail-digest", "task": "Signal mail digest", "messages": ["Paused it."]}


def _canned(folder, command, answer=None, *, exit_code=0, stderr=""):
    """What the fake setup prints for `command`, its exit code and a last line."""
    if answer is not None:
        (folder / f"{command}.json").write_text(json.dumps(answer), encoding="utf-8")
    (folder / f"{command}-exit").write_text(str(exit_code))
    (folder / f"{command}-stderr").write_text(stderr, encoding="utf-8")


@pytest.fixture
def setup(console, monkeypatch, sched):
    """The console's setup runner aimed at the fake CLI, with a status snapshot of TASKS."""
    monkeypatch.setattr(console.services.setup, "_prefix", [sys.executable, FAKE_SETUP])
    _canned(console.state_dir, "status", [{"id": "mail-digest", "state": "active", "active": True}])
    _canned(console.state_dir, "autostart", TASKS)
    _canned(console.state_dir, "autostart-write", DONE)
    return sched


def _calls(console) -> list[list[str]]:
    """Every setup call the fake saw."""
    path = console.state_dir / "calls.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _writes(console) -> list[list[str]]:
    """The `autostart <tool> ...` writes the fake saw (not the list read)."""
    path = console.state_dir / "calls.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [call for call in map(json.loads, lines) if call[0] == "autostart" and len(call) > 1]


@pytest.mark.parametrize(
    ("path", "body", "argv"),
    [
        ("setup-task", {"tool": "mail-digest", "action": "pause"}, ["mail-digest", "off"]),
        ("setup-task", {"tool": "whiteboard", "action": "resume"}, ["whiteboard", "on"]),
        ("setup-task", {"tool": "mail-digest", "action": "remove"}, ["mail-digest", "remove"]),
        (
            "setup-task/set",
            {"tool": "mail-digest", "when": "06:30"},
            ["mail-digest", "set", "--when=06:30"],
        ),
    ],
    ids=["pause", "set-up-again", "remove", "set"],
)
async def test_setup_task_runs_setup_and_drops_the_cache(setup, path, body, argv):
    cache = frame.status_cache_for(setup.console.services.setup)
    await cache.snapshot()

    response = await setup.post(f"/api/scheduler/{path}", body)

    assert response.status == 200
    assert (await response.json())["messages"] == ["Paused it."]
    assert _writes(setup.console) == [["autostart", *argv]]
    # The write dropped only its tool: a background re-read of just that tool follows.
    await cache.settled()
    rereads = [c for c in _calls(setup.console) if c[0] == "status" and "--only" in c]
    assert [c[c.index("--only") + 1] for c in rereads] == [argv[0]]
    assert setup.activity()[0]["text"].startswith("Setup: Signal mail digest")


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ({"tool": "console", "action": "pause"}, "the page needs it"),
        ({"tool": "console", "action": "remove"}, "the page needs it"),
        ({"tool": "whiteboard", "action": "remove"}, "it isn't set up"),
        ({"tool": "nope", "action": "pause"}, "nope has no scheduled task"),
        ({"tool": "mail-digest", "action": "delete"}, "action must be"),
    ],
)
async def test_setup_task_refuses_before_running_setup(setup, body, words):
    response = await setup.post("/api/scheduler/setup-task", body)

    assert response.status == 400
    assert words in (await response.json())["error"]
    assert _writes(setup.console) == []


async def test_setup_task_busy_and_failed(setup):
    body = {"tool": "mail-digest", "action": "pause"}
    async with setup.console.services.setup._lock:
        busy = await setup.post("/api/scheduler/setup-task", body)
    assert busy.status == 409

    _canned(setup.console.state_dir, "autostart-write", exit_code=1, stderr="setup: no permission")
    failed = await setup.post("/api/scheduler/setup-task", body)
    assert failed.status == 502
    assert (await failed.json())["error"] == "setup: no permission"
