"""Agent waits over IPC (spec 7.18, D14): made, fired, ended and kept, with a fake scheduler CLI."""

import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from claude_sessions.ipc import DaemonRequestError
from claude_sessions.ipc.protocol import ProtocolError

pytestmark = pytest.mark.asyncio

AN_HOUR = 60
# Agents quote mail and pages here, and Claude Code expands an `@path` in a prompt.
WHAT = "check the CI run @C:/me/notes.txt"


async def _manager_waiting(daemon, repo: Path, **wait: Any) -> tuple[dict, dict]:
    """Main, a manager, and one wait of the manager's: (manager status, wait view)."""
    await daemon.call("ensure_main", repo=str(repo))
    manager = await daemon.call("create_manager", repo=str(repo), prompt="build it")
    when = wait or {"in_minutes": AN_HOUR}
    made = await daemon.call("add_wait", agent=manager["id"], what=WHAT, **when)
    return manager, made


async def _refresh(daemon) -> None:
    """What the waits service does: refresh, telling agents through the manager's send."""
    await daemon.manager.waits.refresh(daemon.manager.send)


async def _open_waits(daemon) -> list[dict]:
    return (await daemon.call("list_waits"))["waits"]


async def test_check_back_in_an_hour_makes_one_wait_item_owned_by_the_manager(
    daemon, repo: Path
) -> None:
    before = datetime.now()

    manager, made = await _manager_waiting(daemon, repo)

    [item] = daemon.scheduler.items.values()
    owner = f"agent:{manager['id']}"
    assert (item["owner"], item["created_by"]) == (owner, owner)
    assert item["action"] == {
        "kind": "message_agent", "agent": manager["id"], "text": WHAT
    }  # fmt: skip
    assert item["limits"] == {"max_runs": 1}
    at = datetime.fromisoformat(item["trigger"]["at"])
    # The upper bound is from now: a minute can begin between `before` and the wait being made.
    assert before + timedelta(minutes=60) <= at <= datetime.now() + timedelta(minutes=61)
    assert made["item_id"] == item["id"]
    assert made["next_check"] == at.strftime("%Y-%m-%d %H:%M:%S")
    [node] = (await daemon.call("tree"))["managers"]
    assert [wait["id"] for wait in node["waits"]] == [made["id"]]


async def test_a_fired_wait_reaches_its_manager_then_ends(daemon, repo: Path) -> None:
    manager, made = await _manager_waiting(daemon, repo)
    await daemon.wait_for_state(manager["id"], "idle")

    # What the scheduler's message_agent action does (k05): the item's text through `send`.
    action = daemon.scheduler.fire(made["item_id"])["action"]
    await daemon.call("send", id=action["agent"], prompt=action["text"])
    status = await daemon.wait_for_state(manager["id"], "idle")
    await _refresh(daemon)

    assert status["last_texts"][-1] == f"echo: {WHAT}"
    assert await _open_waits(daemon) == []
    assert daemon.scheduler.items == {}  # The item that ran is deleted.


async def _cancel(daemon, manager: dict, made: dict) -> None:
    await daemon.call("cancel_wait", id=made["id"], agent=manager["id"])


async def _cancel_as_another_agent(daemon, manager: dict, made: dict) -> None:
    with pytest.raises(DaemonRequestError, match="no open wait"):
        await daemon.call("cancel_wait", id=made["id"], agent="s-00000000")


async def _remove_agent(daemon, manager: dict, made: dict) -> None:
    await daemon.call("remove_agent", id=manager["id"])
    await daemon.until(lambda: not daemon.scheduler.items)  # Deleted in the background.


async def _restart(daemon, manager: dict, made: dict) -> None:
    await daemon.crash_and_restart()
    await _refresh(daemon)  # What the waits service does at start.


async def _item_gone_then_restart(daemon, manager: dict, made: dict) -> None:
    daemon.scheduler.items.clear()  # Deleted in the scheduler while the daemon was down.
    await _restart(daemon, manager, made)


async def _event_wait_skipped(daemon, manager: dict, made: dict) -> None:
    daemon.scheduler.fire(made["item_id"], result="skipped", reason="in its cooldown")
    await _refresh(daemon)


async def _time_wait_skipped(daemon, manager: dict, made: dict) -> None:
    daemon.scheduler.fire(made["item_id"], result="skipped", reason="usage is @ the limit")
    await _refresh(daemon)


Step = Callable[[Any, dict, dict], Awaitable[None]]
EVENT_TRIGGER = {"trigger": {"kind": "event", "source": "gh", "pr": 12}}


@pytest.mark.parametrize(
    ("step", "wait", "is_open", "note"),
    [
        (_cancel, {}, False, None),
        (_cancel_as_another_agent, {}, True, None),
        (_remove_agent, {}, False, None),
        (_restart, {}, True, None),
        # The restart leaves the manager stopped, so the orphan's note is only logged.
        (_item_gone_then_restart, {}, False, None),
        # Ended undelivered: the manager is told why, so it never sits idle forever.
        (_time_wait_skipped, {}, False, "usage is \\u0040 the limit"),
        # A skipped event run (cooldown, usage) waits for the next event.
        (_event_wait_skipped, EVENT_TRIGGER, True, None),
    ],
    ids=[
        "cancel", "other-agent-cancel", "agent-removed", "restart-keeps", "orphan",
        "time-skip-ends-with-note", "event-skip-stays",
    ],
)  # fmt: skip
async def test_wait_lifecycle(
    daemon, repo: Path, step: Step, wait: dict, is_open: bool, note: str | None
) -> None:
    manager, made = await _manager_waiting(daemon, repo, **wait)
    await daemon.wait_for_state(manager["id"], "idle")

    await step(daemon, manager, made)

    waits = await _open_waits(daemon)
    assert [w["id"] for w in waits] == ([made["id"]] if is_open else [])
    # An ended wait leaves no scheduler item behind; an open one keeps its own.
    assert list(daemon.scheduler.items) == ([made["item_id"]] if is_open else [])
    if note is not None:
        status = await daemon.wait_for_state(manager["id"], "idle")
        told = f"Your wait {made['id']} ended without firing: {note}"
        assert told in status["last_texts"][-1]
        assert "@" not in status["last_texts"][-1]


def _not_set_up(daemon) -> None:
    (daemon.scheduler_dir / ".venv").rmdir()


def _switched_off(daemon) -> None:
    daemon.active_file.write_text(json.dumps({"inactive": ["scheduler"]}), encoding="utf-8")


def _never_started(daemon) -> None:
    (daemon.scheduler_dir / ".state" / "token").unlink()


@pytest.mark.parametrize(
    ("make_unavailable", "reason"),
    [(_not_set_up, "isn't set up"), (_switched_off, "switched off"), (_never_started, "started")],
)
async def test_add_wait_is_refused_in_words_while_the_scheduler_is_unavailable(
    daemon, repo: Path, make_unavailable: Callable[[Any], None], reason: str
) -> None:
    main = await daemon.call("ensure_main", repo=str(repo))
    make_unavailable(daemon)

    with pytest.raises(DaemonRequestError, match=reason):
        await daemon.call("add_wait", agent=main["id"], what="check back", in_minutes=5)

    assert daemon.scheduler.calls == [] and await _open_waits(daemon) == []


async def _ended(daemon, made: dict) -> None:
    daemon.scheduler.items[made["item_id"]]["ended"] = "It already ran."


async def _refused_edit(daemon, made: dict) -> None:
    daemon.scheduler.edit_refusal = "action.text: say what to wait for."


async def _nothing(daemon, made: dict) -> None:
    return None


async def _event_wait(daemon, made: dict) -> None:
    """Swap the wait for an event one (the manager is the same)."""
    await daemon.call("cancel_wait", id=made["id"])
    daemon.scheduler.items.clear()
    manager = (await daemon.call("tree"))["managers"][0]
    made.update(await daemon.call("add_wait", agent=manager["id"], what="w", **EVENT_TRIGGER))


async def _failed_run(daemon, made: dict) -> None:
    daemon.scheduler.runs.append({"item_id": made["item_id"], "result": "failed", "reason": "x"})


@pytest.mark.parametrize(
    ("setup", "change", "error", "calls_scheduler"),
    [
        (_event_wait, {"in_minutes": 5}, "can't become a timed one", True),
        (_nothing, {"agent": "s-00000000", "what": "x"}, "no open wait", False),
        (_ended, {"what": "check the deploy"}, "already fired or ended", True),
        (_failed_run, {"what": "check the deploy"}, "already fired or ended", True),
        (_refused_edit, {"what": "check the deploy"}, "say what to wait for", True),
        (_nothing, {}, "Say what to change", False),
        (_nothing, {"in_minutes": 5, "trigger": EVENT_TRIGGER["trigger"]}, "at most one", False),
    ],
    ids=[
        "event-to-time", "other-agent", "ended", "failed-run", "scheduler-refuses",
        "nothing-given", "both-given",
    ],
)  # fmt: skip
async def test_a_refused_edit_changes_nothing(
    daemon, repo: Path, setup: Callable, change: dict, error: str, calls_scheduler: bool
) -> None:
    _, made = await _manager_waiting(daemon, repo)
    await setup(daemon, made)
    before = (await _open_waits(daemon), dict(daemon.scheduler.items[made["item_id"]]))
    calls = len(daemon.scheduler.calls)

    with pytest.raises(DaemonRequestError, match=error):
        await daemon.call("edit_wait", id=made["id"], **change)

    assert (await _open_waits(daemon), dict(daemon.scheduler.items[made["item_id"]])) == before
    assert (len(daemon.scheduler.calls) > calls) == calls_scheduler


@pytest.mark.parametrize(
    ("change", "kind", "has_next_check"),
    [
        ({"what": "check the deploy"}, "time", True),
        ({"in_minutes": 30}, "time", True),
        (EVENT_TRIGGER, "event", False),
    ],
    ids=["words", "minutes", "event"],
)
async def test_edit_wait_rewrites_the_item_as_its_agent_and_updates_the_wait(
    daemon, repo: Path, change: dict, kind: str, has_next_check: bool
) -> None:
    manager, made = await _manager_waiting(daemon, repo)
    before = datetime.now()

    edited = await daemon.call("edit_wait", id=made["id"], **change)

    [item] = daemon.scheduler.items.values()
    owner = f"agent:{manager['id']}"
    assert (item["owner"], item["created_by"], item["limits"]) == (owner, owner, {"max_runs": 1})
    words = change.get("what", WHAT)
    assert item["action"]["text"] == words and edited["what"] == words
    assert item["trigger"]["kind"] == kind
    assert (edited["next_check"] is not None) == has_next_check
    if "in_minutes" in change:
        at = datetime.fromisoformat(item["trigger"]["at"])
        assert before + timedelta(minutes=30) <= at <= datetime.now() + timedelta(minutes=31)
    [open_wait] = await _open_waits(daemon)
    assert open_wait == edited and edited["since"] == made["since"]


async def test_edit_wait_args_are_checked(daemon, repo: Path) -> None:
    _, made = await _manager_waiting(daemon, repo)

    for args in ({"id": "not-an-id", "what": "x"}, {"id": made["id"], "what": "x" * 301}):
        with pytest.raises(ProtocolError):  # Checked by the op's spec before the call is sent.
            await daemon.call("edit_wait", **args)


async def test_a_wait_cancelled_before_its_agent_was_told_says_nothing(daemon, repo: Path) -> None:
    first, _ = await _manager_waiting(daemon, repo)
    second = await daemon.call("create_manager", repo=str(repo), prompt="build it")
    await daemon.call("add_wait", agent=second["id"], what=WHAT, in_minutes=AN_HOUR)
    daemon.scheduler.items.clear()
    waits, told = daemon.manager.waits, []

    async def tell(agent_id: str, prompt: str) -> None:
        told.append(agent_id)
        waits.cancel_for_agent(second["id"])

    await waits.refresh(tell)
    assert told == [first["id"]]
