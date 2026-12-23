"""Room full auto: a request run under it is allowed without asking, and every call is logged."""

import asyncio

import pytest
from support.approval_daemon import WAIT_S

from claude_sessions.approvals import ApprovalRequest, FullAutoLog


async def _wait_idle(daemon, agent_id: str) -> None:
    """Wait for the turn to end, so the next send starts a new one."""
    async with asyncio.timeout(WAIT_S):
        while (await daemon.call("status", id=agent_id))["state"] != "idle":
            await asyncio.sleep(0.01)


def _request(is_room_full_auto: bool, is_room: bool) -> ApprovalRequest:
    return ApprovalRequest(
        "s-1",
        "room abcdef12",
        "Bash",
        "run ls",
        room_full_auto=is_room_full_auto,
        is_room=is_room,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("is_local_on", "is_room_on", "is_room", "is_allowed", "logged"),
    [
        (False, False, False, False, 0),
        (True, False, False, True, 1),
        # A room's full auto: its calls are recorded by the hook that sees them all, not here.
        (False, True, True, True, 0),
        (True, True, True, True, 0),
        # The owner's own full auto doesn't answer for a room run.
        (True, False, True, False, 0),
    ],
)
async def test_auto_allow_table(
    make_daemon, is_local_on: bool, is_room_on: bool, is_room: bool, is_allowed: bool, logged: int
) -> None:
    daemon = await make_daemon()
    await daemon.call("set_full_auto", on=is_local_on)

    answer = daemon.router.auto_allow(_request(is_room_on, is_room))
    await daemon.router.full_auto_log.drain()

    assert answer is is_allowed
    assert len(daemon.brief_argvs) == logged


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool_name", "is_room_on", "is_local_on", "expected"),
    [
        ("Bash", True, False, "allowed"),
        ("mcp__mail__mail_send", True, False, "allowed"),
        # Not a tool call, so no hook sees it: a host that a sandboxed command wants to reach.
        ("SandboxNetworkAccess", True, False, "refused"),
        ("NameOfALaterCli", True, False, "refused"),
        ("mcp__sessions__create_manager", True, False, "refused"),
        # A room without its own full auto: the owner's own full auto answers nothing for it.
        ("Bash", False, True, "asked"),
        ("SandboxNetworkAccess", False, True, "refused"),
        ("SandboxNetworkAccess", False, False, "asked"),
    ],
)
async def test_full_auto_covers_only_what_the_room_allows(
    make_daemon, tool_name: str, is_room_on: bool, is_local_on: bool, expected: str
) -> None:
    daemon = await make_daemon()  # Nobody is looking at a console.
    agent_id = (await daemon.call("start", repo=str(daemon.repo), prompt="one"))["id"]
    await daemon.next_decision()  # The first call is answered by the fake dialog.
    await _wait_idle(daemon, agent_id)
    daemon.dialog_titles.clear()

    # A room's policy on the record, as RoomPolicy.to_record() writes it.
    record = daemon.manager.session(agent_id).record
    record.room_origin = "cd" * 32
    record.room_policy = {
        "mode": "secure",
        "picks": ["Bash"],
        "folder": "/x",
        "full_auto": is_room_on,
    }
    await daemon.call("set_full_auto", on=is_local_on)
    daemon.tool_name = tool_name
    await daemon.call("send", id=agent_id, prompt="two")
    decision = await daemon.next_decision()
    await daemon.router.full_auto_log.drain()

    assert decision.behavior == ("deny" if expected == "refused" else "allow")
    assert len(daemon.dialog_titles) == int(expected == "asked")
    # Under the room's own full auto the hook records the call; this path has no hook.
    assert len(daemon.brief_argvs) == int(expected == "allowed" and not is_room_on)
    if expected == "refused":
        assert f"This room doesn't allow {tool_name}" in decision.message


@pytest.mark.asyncio
async def test_room_calls_cant_push_the_owners_out_of_the_brief() -> None:
    written: list[list[str]] = []

    async def run_brief(argv: list[str]) -> None:
        written.append(argv)

    log = FullAutoLog(run_brief)
    for _ in range(250):
        log.log(_request(True, True))
    for _ in range(5):
        log.log(ApprovalRequest("own-1", "Demo", "Bash", "run ls"))
    await log.drain()

    titles = [argv[argv.index("log") + 2] for argv in written]
    assert titles[:5] == ["Full auto ran Bash in Demo"] * 5
    assert titles[-1] == "Full auto ran 50 more calls than the brief lists"


@pytest.mark.asyncio
async def test_the_shutdown_drain_gives_up(caplog: pytest.LogCaptureFixture) -> None:
    async def hang(argv: list[str]) -> None:
        await asyncio.Event().wait()

    log = FullAutoLog(hang)
    log.log(_request(True, True))
    log.log(ApprovalRequest("own-1", "Demo", "Bash", "run ls"))
    async with asyncio.timeout(WAIT_S):
        await log.drain(0.05)
    # The one being written is counted too, and the owner's are named.
    assert "2 full-auto calls weren't written to the brief in time, 1 of them the owner's" in (
        caplog.text
    )


@pytest.mark.asyncio
async def test_the_drain_counts_the_more_calls_entry_being_written(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def hang_on_the_last(argv: list[str]) -> None:
        if "more calls" in argv[argv.index("log") + 2]:
            await asyncio.Event().wait()

    log = FullAutoLog(hang_on_the_last)
    for _ in range(250):
        log.log(_request(True, True))
    async with asyncio.timeout(WAIT_S):
        await log.drain(0.5)

    assert "50 full-auto calls weren't written" in caplog.text
