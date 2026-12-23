"""Approval routing and local full auto (m1-d08) through the real gate, router and IPC ops.

The security table covers permission mode x full auto x viewer presence; each
row ends as a console card, the desktop dialog, or an allow logged to the fake
brief runner. Subagent calls reach the same can_use_tool and are routed alike.
"""

import asyncio
import contextlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from support.approval_daemon import WAIT_S, ApprovalDaemon

from claude_sessions.approvals import ApprovalRequest, FullAutoSwitch
from claude_sessions.approvals.full_auto_log import brief_log_argv

SHORT_TIMEOUT_S = 0.3
POLL_S = 0.01
CONSOLE, DIALOG, AUTO = "console", "dialog", "auto"


async def wait_idle(daemon: ApprovalDaemon, agent_id: str) -> None:
    """Wait for the turn to end, so the next send starts a new one."""
    async with asyncio.timeout(WAIT_S):
        while (await daemon.call("status", id=agent_id))["state"] != "idle":
            await asyncio.sleep(POLL_S)


ROWS = [
    (mode, is_full_auto, presence, False, AUTO if is_full_auto else route)
    for mode in ("default", "acceptEdits")
    for is_full_auto in (False, True)
    for presence, route in (("fresh", CONSOLE), ("lapsed", DIALOG), ("none", DIALOG))
] + [
    ("acceptEdits", False, "fresh", True, CONSOLE),
    ("default", False, "none", True, DIALOG),
    ("default", True, "none", True, AUTO),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("mode", "is_full_auto", "presence", "is_subagent", "route"), ROWS)
async def test_routing_table(
    make_daemon, mode: str, is_full_auto: bool, presence: str, is_subagent: bool, route: str
) -> None:
    daemon = await make_daemon()
    daemon.subagent_id = "sub-1" if is_subagent else None
    assert (await daemon.call("set_full_auto", on=is_full_auto))["full_auto"] is is_full_auto
    await daemon.set_presence(presence)

    await daemon.call("start", repo=str(daemon.repo), prompt="go", permission_mode=mode)
    if route != AUTO:
        approval = await daemon.next_approval()
        assert (approval["route"], approval["tool"]) == (route, "Bash")
    if route == CONSOLE:
        assert approval["is_whole"] is True  # a plain short command, through the real gate
        assert (await daemon.call("approve", id=approval["id"], allow=True))["answered"]
    decision = await daemon.next_decision()
    await daemon.router.full_auto_log.drain()

    assert decision.behavior == "allow"
    assert bool(daemon.dialog_titles) is (route == DIALOG)
    assert daemon.approvals.empty()  # Exactly one approval event, and none under full auto.
    if route == AUTO:
        [argv] = daemon.brief_argvs
        assert argv[argv.index("log") + 1] == "done" and "--untrusted" in argv
        assert "Bash" in argv[argv.index("log") + 2]
    else:
        assert daemon.brief_argvs == []


@pytest.mark.asyncio
async def test_turning_full_auto_off_makes_a_running_session_ask_again(make_daemon) -> None:
    daemon = await make_daemon()
    await daemon.call("set_full_auto", on=True)
    agent_id = (await daemon.call("start", repo=str(daemon.repo), prompt="one"))["id"]
    assert (await daemon.next_decision()).behavior == "allow"
    await wait_idle(daemon, agent_id)

    await daemon.call("set_full_auto", on=False)
    await daemon.set_presence("fresh")
    await daemon.call("send", id=agent_id, prompt="two")
    approval = await daemon.next_approval()
    await daemon.call("approve", id=approval["id"], allow=False)

    assert (await daemon.next_decision()).behavior == "deny"


@pytest.mark.asyncio
async def test_a_bypass_start_is_refused_with_full_auto_on(make_daemon) -> None:
    daemon = await make_daemon()
    await daemon.call("set_full_auto", on=True)

    reply = await daemon.raw_reply(
        "start", {"repo": str(daemon.repo), "prompt": "go", "permission_mode": "bypassPermissions"}
    )

    assert reply["ok"] is False and "bypassPermissions" in reply["error"]
    assert await daemon.call("list") == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("presence", "how"), [("fresh", "deny"), ("fresh", "timeout"), ("none", "deny")]
)
async def test_deny_or_the_timeout_denies(make_daemon, presence: str, how: str) -> None:
    daemon = await make_daemon(SHORT_TIMEOUT_S if how == "timeout" else WAIT_S)
    daemon.dialog_answer = False
    await daemon.set_presence(presence)

    await daemon.call("start", repo=str(daemon.repo), prompt="go")
    approval = await daemon.next_approval()
    if presence == "fresh" and how == "deny":
        await daemon.call("approve", id=approval["id"], allow=False)

    assert (await daemon.next_decision()).behavior == "deny"


@pytest.mark.parametrize(
    ("saved", "is_on"),
    [('{"full_auto": true}', True), ('{"full_auto": "yes"}', False), ("not json", False)],
)
def test_full_auto_is_saved_and_a_bad_file_reads_as_off(
    tmp_path: Path, saved: str, is_on: bool
) -> None:
    path = tmp_path / "full-auto.json"
    path.write_text(saved, encoding="utf-8")
    assert FullAutoSwitch(path).is_on is is_on

    FullAutoSwitch(path).set(True)
    assert FullAutoSwitch(path).is_on is True  # As a restarted daemon reads it.


@pytest.mark.asyncio
async def test_an_approve_from_the_chat_closes_the_open_dialog(make_daemon) -> None:
    daemon = await make_daemon()
    daemon.is_dialog_held = True

    await daemon.call("start", repo=str(daemon.repo), prompt="go")
    approval = await daemon.next_approval()
    assert approval["route"] == "dialog"
    assert (await daemon.call("approve", id=approval["id"], allow=True))["answered"]

    assert (await daemon.next_decision()).behavior == "allow"
    await asyncio.wait_for(daemon.dialog_closed.wait(), WAIT_S)


@pytest.mark.parametrize(("was_on", "turn_on"), [(True, False), (False, True)])
def test_a_failed_save_leaves_full_auto_off(tmp_path: Path, was_on: bool, turn_on: bool) -> None:
    path = tmp_path / "full-auto.json"
    path.write_text(f'{{"full_auto": {"true" if was_on else "false"}}}', encoding="utf-8")
    switch = FullAutoSwitch(path)
    (tmp_path / "full-auto.json.tmp").mkdir()  # The save's temp file can't be written.

    with pytest.raises(OSError):
        switch.set(turn_on)

    assert switch.is_on is False


def test_the_brief_entry_drops_characters_the_brief_refuses() -> None:
    # A variation selector and a Hangul filler pass isprintable(); a bell doesn't.
    sneaky = "git push\ufe0f\u3164\x07 --force"
    request = ApprovalRequest("s-1", "web\ufe0fshop", "Bash", sneaky)

    argv = brief_log_argv(request)
    title, detail = argv[argv.index("log") + 2], argv[argv.index("--detail") + 1]

    assert title == "Full auto ran Bash in web shop"
    assert detail == "s-1: git push    --force"


@pytest.mark.asyncio
async def test_a_console_that_restarts_gets_its_waiting_requests_again(make_daemon) -> None:
    daemon = await make_daemon()
    await daemon.set_presence("fresh")
    first = daemon.subscribe()
    await anext(first)
    await daemon.call("start", repo=str(daemon.repo), prompt="go")
    approval = await daemon.next_approval()

    # It stops without a word: new requests go to the dialog at once, not after its 90 s.
    await first.aclose()
    async with asyncio.timeout(WAIT_S):
        while daemon.router.presence.is_fresh:
            await asyncio.sleep(POLL_S)

    async def waiting(client: str) -> list[dict]:
        stream = daemon.subscribe(client)
        lines = []
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(SHORT_TIMEOUT_S):
                while True:
                    lines.append(await anext(stream))
        await stream.aclose()
        return [line for line in lines if line["type"] == "approval"]

    [again] = await waiting("console")
    assert (again["id"], again["description"]) == (approval["id"], approval["description"])
    assert datetime.fromisoformat(again["asked_at"]) <= datetime.now(UTC)
    assert await waiting("voice") == []  # it would say it twice

    assert (await daemon.call("approve", id=again["id"], allow=True))["answered"]
    await daemon.next_decision()
    assert await waiting("console") == []
