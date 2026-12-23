"""create_manager's pick over IPC: today's launch with no settings, the why kept, usage obeyed."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from support.fakes import FakeAdapter

from claude_sessions.agents import NOT_INSTALLED_WORDS, RoutingAdapter
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.config import Settings
from claude_sessions.daemon.rooms.usage import refuse_when_paused
from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.usage_guard import UsageLimits
from claude_sessions.ipc import DaemonRequestError, ProtocolError
from claude_sessions.models import Source
from claude_sessions.models.picks import NOT_LOADED_WORDS, pick_inputs

pytestmark = pytest.mark.asyncio


def fake_usage(monkeypatch: pytest.MonkeyPatch, used: float, limit: int = 90) -> list[list[str]]:
    """The usage tool reports the weekly window at `used`; returns the calls it got."""
    calls: list[list[str]] = []
    resets = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    week = {"used_pct": used, "resets_at": resets, "is_fresh": True}

    async def command(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        calls.append(args)
        over = used >= float(args[args.index("--weekly-pct") + 1])
        verdict = {"verdict": "pause" if over else "go", "code": "over_limit" if over else "ok"}
        reason = "weekly usage is high" if over else ""
        return json.dumps({**verdict, "reason": reason, "windows": {"seven_day": week}}).encode()

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", command)
    return calls


async def test_create_manager_records_why(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch, model_files
) -> None:
    model_files[0].write_text('[models]\nmanager = "opus"\n')
    calls = fake_usage(monkeypatch, 75)
    args = {"repo": str(repo), "prompt": "hi"}

    normal = await daemon.call("create_manager", **args)
    small = await daemon.call("create_manager", size="small", **args)
    named = await daemon.call("create_manager", model="haiku", **args)

    # No settings file: the manager setting, even with usage low. Only a size says otherwise.
    models = [client.options.model for client in daemon.factory.clients]
    assert models == ["opus", "sonnet", "haiku"]
    assert normal["model_why"].startswith("Normal orchestration job, and Claude weekly 75% used")
    assert "weekly 75% used" in small["model_why"]
    assert (small["model_label"], small["source"]) == ("Sonnet", "claude")
    assert named["model_why"] == "Asked for by name."
    # The guard reuses the pick's answer, so the tool is asked once for each pick.
    assert len([call for call in calls if call[0] == "check"]) == 2

    await daemon.wait_for_state(small["id"], "idle")
    await daemon.crash_and_restart()
    nodes = {node["id"]: node for node in (await daemon.call("tree"))["managers"]}
    assert nodes[small["id"]]["model_why"] == small["model_why"]


async def test_older_file_without_why_loads(daemon, repo: Path) -> None:
    made = await daemon.call("create_manager", repo=str(repo), prompt="a")
    await daemon.wait_for_state(made["id"], "idle")
    await daemon.manager.stop_all()
    data = json.loads(daemon.records_file.read_text())
    del data["model_why"]
    daemon.records_file.write_text(json.dumps(data))

    await daemon.crash_and_restart()

    [node] = (await daemon.call("tree"))["managers"]
    assert (node["id"], node["model_why"]) == (made["id"], None)


@pytest.mark.parametrize(
    ("cap", "used", "starts"),
    [(None, 92, False), (50, 60, False), ("none", 99, True), (95, 92, True)],
)
async def test_used_up_and_the_owners_cap(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch, model_settings, cap, used, starts
) -> None:
    model_settings.write_text(json.dumps({"version": 1, "usage_cap": cap}))
    fake_usage(monkeypatch, used)
    args = {"repo": str(repo), "prompt": "hi"}

    if starts:
        assert (await daemon.call("create_manager", **args))["role"] == "manager"
    else:
        with pytest.raises(DaemonRequestError, match="Usage guard"):
            await daemon.call("create_manager", **args)
        assert await daemon.call("create_manager", force=True, **args)


async def test_refused_picks_start_nothing(daemon, repo: Path) -> None:
    args = {"repo": str(repo), "prompt": "hi"}

    with pytest.raises(DaemonRequestError, match="Local models are off"):
        await daemon.call("create_manager", prefer="local", **args)
    with pytest.raises(ProtocolError, match="size must be one of"):
        await daemon.call("create_manager", size="huge", **args)

    assert daemon.factory.clients == []


@pytest.mark.parametrize("has_local", [False, True])
async def test_only_a_source_that_can_start_is_picked(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch, model_settings, has_local
) -> None:
    async def listed(url: str):
        return (("example", True),)

    monkeypatch.setattr(pick_inputs, "list_local_models", listed)
    trial = {"model": "local/example", "passed_on": "2027-01-25"}
    on = {"claude": True, "local": True}
    model_settings.write_text(
        json.dumps({"version": 1, "sources": on, "trials": {"building": trial}})
    )
    adapters = {Source.CLAUDE: ClaudeAdapter(daemon.factory)}
    if has_local:
        adapters[Source.LOCAL] = FakeAdapter()
    daemon.adapter = RoutingAdapter(adapters)
    await daemon.crash_and_restart()
    args = {"repo": str(repo), "prompt": "hi", "size": "small"}

    made = await daemon.call("create_manager", **args)

    assert made["source"] == ("local" if has_local else "claude")
    if not has_local:
        for ask in ({"prefer": "local"}, {"model": "local/example"}):
            with pytest.raises(DaemonRequestError, match=NOT_INSTALLED_WORDS[Source.LOCAL]):
                await daemon.call("create_manager", **args, **ask)


@pytest.mark.parametrize(
    ("cap", "used", "is_refused"),
    [(None, 89, False), (None, 92, True), (50, 60, True), ("none", 99, False)],
)
async def test_a_room_obeys_the_owners_cap(
    monkeypatch: pytest.MonkeyPatch, model_settings, cap, used, is_refused
) -> None:
    if cap is not None:
        model_settings.write_text(json.dumps({"version": 1, "usage_cap": cap}))
    fake_usage(monkeypatch, used)

    if is_refused:
        with pytest.raises(SessionError, match="Usage guard"):
            await refuse_when_paused(Settings(), object())
    else:
        await refuse_when_paused(Settings(), object())


@pytest.mark.parametrize(("cap", "is_forced"), [(None, True), ("none", False)])
async def test_a_start_usage_cant_refuse_barely_waits_for_it(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch, model_settings, cap, is_forced
) -> None:
    answer = asyncio.Event()

    async def slow(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        await answer.wait()
        return b'{"verdict": "pause", "code": "over_limit", "reason": "late"}'

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", slow)
    monkeypatch.setattr("claude_sessions.ipc.ops.agent_pick.UNREFUSABLE_WAIT_S", 0.05)
    model_settings.write_text(json.dumps({"version": 1, "usage_cap": cap}))

    try:
        async with asyncio.timeout(5):
            made = await daemon.call("create_manager", repo=str(repo), prompt="a", force=is_forced)
    finally:
        answer.set()

    assert made["model_why"] == "Balanced style: today's model, usage unknown."


async def test_the_callers_why_is_kept_as_one_clean_line_until_the_model_changes(
    daemon, repo: Path
) -> None:
    why = "  Tricky\n\tone\u202e\x07 here  "

    made = await daemon.call("create_manager", repo=str(repo), prompt="a", why=why)
    assert made["model_why"] == "Tricky one here. Balanced style: today's model, usage unknown."

    await daemon.wait_for_state(made["id"], "idle")
    switched = await daemon.call("set_model", agent=made["id"], model="haiku")

    assert (switched["model"], switched["model_why"]) == ("haiku", None)


async def test_a_named_model_says_what_the_ceiling_did(daemon, repo: Path, model_files) -> None:
    model_files[1].write_text('{"highest": "sonnet"}')

    made = await daemon.call("create_manager", repo=str(repo), prompt="a", model="opus")

    assert made["model"] == "sonnet"
    assert made["model_why"].startswith("Asked for by name. ")
    assert "sonnet" in made["model_why"]
    given = await daemon.call(
        "create_manager", repo=str(repo), prompt="a", model="opus", why="x" * 200
    )
    # The caller's why comes first and Signal's sentence stays whole.
    assert given["model_why"] == f"{'x' * 200}. {made['model_why']}"


async def test_a_named_local_model_that_isnt_loaded_says_so(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch, model_settings
) -> None:
    async def listed(url: str):
        return (("example", False), ("example-abliterated", True))

    monkeypatch.setattr(pick_inputs, "list_local_models", listed)
    model_settings.write_text(json.dumps({"version": 1, "sources": {"local": True}}))
    daemon.adapter = RoutingAdapter(
        {Source.CLAUDE: ClaudeAdapter(daemon.factory), Source.LOCAL: FakeAdapter()}
    )
    await daemon.crash_and_restart()
    args = {"repo": str(repo), "prompt": "a"}

    made = await daemon.call("create_manager", model="local/example", **args)

    assert made["model_why"] == f"Asked for by name. {NOT_LOADED_WORDS}"
    with pytest.raises(DaemonRequestError, match="isn't pinned"):
        await daemon.call("create_manager", model="local/example-abliterated", **args)
    await daemon.wait_for_state(made["id"], "idle")
    with pytest.raises(DaemonRequestError, match="isn't pinned"):
        await daemon.call("set_model", agent=made["id"], model="local/example-abliterated")


@pytest.mark.parametrize(("used", "asked"), [(10, 1), (95, 2)])
async def test_a_go_is_reused_and_a_pause_is_asked_again(
    monkeypatch: pytest.MonkeyPatch, used, asked
) -> None:
    calls = fake_usage(monkeypatch, used)

    for _ in range(2):
        await pick_inputs.read_usage(UsageLimits(90, 90))

    assert len(calls) == asked


async def test_an_unforced_start_waits_for_a_slow_usage_tool(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def slow(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        await asyncio.sleep(0.3)
        return b'{"verdict": "pause", "code": "over_limit", "reason": "slow but sure"}'

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", slow)
    monkeypatch.setattr("claude_sessions.ipc.ops.agent_pick.UNREFUSABLE_WAIT_S", 0.05)

    with pytest.raises(DaemonRequestError, match="Usage guard: slow but sure"):
        await daemon.call("create_manager", repo=str(repo), prompt="a")

    assert daemon.factory.clients == []
