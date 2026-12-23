"""POST /api/scheduler/commands: Allow, Deny and no answer, and one dialog at a time."""

import json
from types import SimpleNamespace

import pytest

from signal_console.server.routes.scheduler import commands

LIST = {"todo-board-sync": ["whiteboard", "todo", "sync"], "brief": ["brief", "log"]}
DENIED = {"ok": False, "error": "Denied on the desktop."}
NOT_CHANGED = "allowed commands not changed: Denied on the desktop."


@pytest.mark.parametrize(
    ("reply", "elapsed", "timed_out", "row"),
    [
        ({"ok": True, "commands": LIST}, 3.0, False, "allowed commands approved (2)"),
        (DENIED, 3.0, False, NOT_CHANGED),
        (DENIED, 121.0, True, NOT_CHANGED),
    ],
    ids=["allow", "deny", "no-answer"],
)
async def test_commands_set_answers_allow_deny_and_no_answer(
    sched, monkeypatch, reply, elapsed, timed_out, row
):
    clock = iter([0.0, elapsed])
    monkeypatch.setattr(commands, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    sched.cli.canned("commands-set", reply, exit_code=0 if reply["ok"] else 1)

    response = await sched.post("/api/scheduler/commands", {"commands": LIST})

    call = sched.cli.calls("commands-set")[0]
    assert response.status == 200
    assert await response.json() == {**reply, "timed_out": timed_out}
    assert call["argv"] == ["commands", "set", "--json", "--creator", "page"]
    assert json.loads(call["stdin"]) == LIST and call["token"] == "tok-123"
    assert (sched.activity()[0]["kind"], sched.activity()[0]["text"]) == ("setup", row)


async def test_a_second_set_while_the_dialog_is_up_is_409(sched):
    async with commands._DIALOG_LOCK:
        response = await sched.post("/api/scheduler/commands", {"commands": LIST})

    assert response.status == 409
    assert sched.cli.was_never_run()
