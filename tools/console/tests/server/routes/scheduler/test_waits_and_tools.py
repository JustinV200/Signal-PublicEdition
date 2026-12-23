"""Cancelling an agent wait goes to the daemon; tool actions only reach contract tools."""

import pytest

WAIT = {
    "id": "w-0a1b2c3d",
    "agent": "m-1",
    "what": "PR #42 merges",
    "since": "2026-12-15 13:40:00",
}


async def test_cancel_wait_goes_to_the_daemon(sched):
    sched.console.daemon.results["cancel_wait"] = WAIT

    response = await sched.post("/api/scheduler/wait/cancel", {"id": "w-0a1b2c3d"})

    assert response.status == 200
    assert (await response.json())["wait"]["since"] == "2026-12-15T13:40:00"
    assert ("cancel_wait", {"id": "w-0a1b2c3d"}) in sched.console.daemon.requests
    assert sched.activity()[0]["kind"] == "cancelled"
    assert sched.activity()[0]["text"] == "wait: PR #42 merges (m-1)"
    assert (await sched.post("/api/scheduler/wait/cancel", {"id": "w-x"})).status == 400
    sched.console.daemon.op_errors["cancel_wait"] = "no such wait"
    refused = await sched.post("/api/scheduler/wait/cancel", {"id": "w-0a1b2c3d"})
    assert refused.status == 502 and (await refused.json())["error"] == "no such wait"


@pytest.mark.parametrize(
    "body",
    [
        {"tool": "nope", "id": "wake", "action": "run"},
        {"tool": "scheduler", "id": "wake", "action": "run"},
        {"tool": "mail", "id": "wake", "action": "run"},
        {"tool": "sleepmode", "id": "wake", "action": "delete"},
        {"tool": "sleepmode", "id": "-x", "action": "run"},
    ],
)
async def test_tool_actions_refuse_anything_but_a_contract_tool_and_action(sched, body):
    response = await sched.post("/api/scheduler/tool-action", body)

    assert response.status == 400
    assert sched.cli.was_never_run()


@pytest.mark.parametrize(("exit_code", "status"), [(0, 200), (1, 502)])
async def test_tool_action_runs_the_tools_own_command(sched, exit_code, status):
    sched.cli.canned("trading-desk-schedules", exit_code=exit_code, stderr="trading-desk: no")

    response = await sched.post(
        "/api/scheduler/tool-action", {"tool": "trading-desk", "id": "eod", "action": "run"}
    )

    assert response.status == status
    call = sched.cli.calls("trading-desk-schedules")[0]
    assert call["argv"] == ["trading-desk", "schedules", "run", "eod"]
    if status == 502:
        assert (await response.json())["error"] == "no"
    else:
        row = sched.activity()[0]
        assert (row["kind"], row["text"]) == ("run now", "Trading desk: eod")


@pytest.mark.parametrize(
    ("path", "body", "argv"),
    [
        ("tool-action", {"action": "remove", "id": "eod"}, ["schedules", "remove", "eod"]),
        (
            "tool-set",
            {"id": "premarket", "when": "08:45"},
            ["schedules", "set", "premarket", "--when=08:45"],
        ),
        (
            "tool-set",
            {"id": "eod", "options": {"timeout": 5, "dry-run": True, "mode": "fast"}},
            ["schedules", "set", "eod", "--timeout=5", "--dry-run=true", "--mode=fast"],
        ),
    ],
    ids=["remove", "set-when", "set-options"],
)
async def test_tool_remove_and_set_build_the_tools_own_command(sched, path, body, argv):
    response = await sched.post(f"/api/scheduler/{path}", {"tool": "trading-desk", **body})

    assert response.status == 200
    assert sched.cli.calls("trading-desk-schedules")[0]["argv"] == ["trading-desk", *argv]
    assert sched.activity()[0]["kind"] in ("removed", "changed")


@pytest.mark.parametrize(
    "body",
    [
        {"id": "eod", "when": "-x"},
        {"id": "eod", "when": "1" * 41},
        {"id": "eod", "options": {"--x": 1}},
        {"id": "eod", "options": {"a": "line\nbreak"}},
        {"id": "eod", "options": {"wh": 1}},
        {"id": "eod"},
    ],
    ids=["flag-when", "long-when", "flag-option", "control-char", "when-prefix", "nothing"],
)
async def test_tool_set_refuses_bad_input_before_any_command(sched, body):
    response = await sched.post("/api/scheduler/tool-set", {"tool": "trading-desk", **body})

    assert response.status == 400
    assert sched.cli.was_never_run()


async def test_tool_set_failure_is_a_502_with_the_tools_line(sched):
    sched.cli.canned("trading-desk-schedules", exit_code=1, stderr="trading-desk: not a time")

    response = await sched.post(
        "/api/scheduler/tool-set", {"tool": "trading-desk", "id": "eod", "when": "99:99"}
    )

    assert response.status == 502
    assert (await response.json())["error"] == "not a time"


async def test_wait_edit_goes_to_the_daemon(sched):
    daemon = sched.console.daemon
    daemon.results["edit_wait"] = WAIT
    trigger = {"kind": "time", "in_minutes": 30}

    response = await sched.post(
        "/api/scheduler/wait/edit",
        {"id": "w-0a1b2c3d", "what": "PR #42 merges", "trigger": trigger},
    )

    assert response.status == 200
    assert (await response.json())["wait"]["what"] == "PR #42 merges"
    assert ("edit_wait", {"id": "w-0a1b2c3d", "what": "PR #42 merges", "trigger": trigger}) in (
        daemon.requests
    )
    assert sched.activity()[0]["kind"] == "changed"
    for bad in ({"id": "w-x", "what": "x"}, {"id": "w-0a1b2c3d"}, {"id": "w-0a1b2c3d", "what": ""}):
        assert (await sched.post("/api/scheduler/wait/edit", bad)).status == 400
    daemon.op_errors["edit_wait"] = "unknown op 'edit_wait'; expected one of add_wait"
    old = await sched.post("/api/scheduler/wait/edit", {"id": "w-0a1b2c3d", "what": "x"})
    assert old.status == 502 and "restart it to edit waits" in (await old.json())["error"]
    daemon.op_errors["edit_wait"] = "no such wait"
    refused = await sched.post("/api/scheduler/wait/edit", {"id": "w-0a1b2c3d", "what": "x"})
    assert (await refused.json())["error"] == "no such wait"
