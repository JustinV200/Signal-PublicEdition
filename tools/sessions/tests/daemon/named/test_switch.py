"""switch_named and named_models: running, stopped, and into a new chat."""

import asyncio
import json

import pytest
from support.named import NAME
from support.switching import TARGET, TARGET_LABEL, silent, use_up_claude

from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


async def options(rig) -> tuple[dict, dict]:
    """The menu, and {source: how} of its groups."""
    menu = await rig.daemon.call("named_models", name=NAME)
    return menu, {group["source"]: group["how"] for group in menu["groups"]}


async def test_a_stopped_one_keeps_its_chat_within_its_source_only(rig) -> None:
    await rig.open()
    await rig.talk("one")
    conversation = rig.record.claude_session_id
    await rig.daemon.call("stop", id=rig.agent)

    menu, how = await options(rig)
    assert menu["refused"] is None and how["local"] == "new_chat" and how["claude"] != "new_chat"
    refused = await rig.switch(TARGET)
    assert refused["refused"] == "needs_new_chat" and TARGET_LABEL in refused["error"]
    done = await rig.switch("opus")
    assert (done["state"], done["is_local"]) == ("switched", False)
    assert len(rig.processes) == 1

    await rig.talk("two")
    assert (rig.processes[1].spec.model, rig.processes[1].spec.resume) == ("opus", conversation)


@pytest.mark.parametrize("state", ["never started", "stopped", "idle", "working"])
async def test_a_new_chat_forgets_the_old_one_whatever_it_does(rig, state: str) -> None:
    await rig.open()
    if state != "never started":
        await rig.talk("one")
    if state == "stopped":
        await rig.daemon.call("stop", id=rig.agent)
    if state == "working":
        rig.claude.reply = rig.processes[0].reply = silent
        await rig.send("two")
        await rig.daemon.wait_for_state(rig.agent, "working")
    old, count = rig.record.claude_session_id, len(rig.processes)

    done = await rig.switch(TARGET, new_chat=True)
    assert done == {"state": "switched", "label": TARGET_LABEL, "is_local": True}
    assert rig.record.state.value == "stopped" and rig.record.claude_session_id != old
    assert len(rig.processes) == count and all(process.is_gone for process in rig.processes)

    await rig.talk("fresh")
    spec = rig.local.sessions[0].spec
    assert (spec.model, spec.resume) == ("warm", None)
    assert spec.session_id == rig.record.claude_session_id
    assert rig.local.sessions[0].prompts == ["fresh"]


async def test_a_running_one_moves_with_its_chat(rig) -> None:
    await rig.open()
    await rig.talk("one")
    _, how = await options(rig)
    assert how == {**how, "claude": "live", "local": "restart"}
    done = await rig.switch(TARGET)
    assert (done["state"], done["is_local"]) == ("started", True)
    # Sent while it moves: it waits, and the new model gets it once.
    await rig.send("two")
    await rig.daemon.until(lambda: rig.session.hold is None and rig.prompts.count("two") == 1)
    assert rig.record.model == TARGET
    assert "two" in rig.local.sessions[0].prompts


async def test_a_refused_new_chat_changes_nothing(rig, model_settings) -> None:
    await rig.open()
    await rig.talk("one")
    before = (rig.record.claude_session_id, rig.record.model)
    on = json.loads(model_settings.read_text())
    model_settings.write_text(json.dumps({**on, "sources": {"claude": True, "local": False}}))
    for model in (TARGET, "local/bad?name"):
        with pytest.raises(DaemonRequestError):
            await rig.switch(model, new_chat=True)
    model_settings.write_text(json.dumps(on))
    rig.damage()
    with pytest.raises(DaemonRequestError):
        await rig.switch(TARGET, new_chat=True)
    rig.set_up()

    assert (rig.record.claude_session_id, rig.record.model) == before
    await rig.talk("two")
    assert rig.processes[0].prompts == ["one", "two"] and len(rig.processes) == 1


async def test_a_new_chat_moves_to_claude_only_while_it_has_usage(rig, monkeypatch) -> None:
    rig.set_up(model=TARGET)
    await rig.open()
    await rig.talk("one")
    before = (rig.record.claude_session_id, rig.record.model)
    use_up_claude(monkeypatch)
    with pytest.raises(DaemonRequestError, match="Claude is used up"):
        await rig.switch("sonnet", new_chat=True)
    assert (rig.record.claude_session_id, rig.record.model) == before
    assert not rig.processes[0].is_gone


async def test_a_new_chat_leaves_a_used_up_claude(rig, monkeypatch) -> None:
    await rig.open()
    await rig.talk("one")
    use_up_claude(monkeypatch)
    # Within Claude the ordinary switch doesn't ask either; away from it, no notes are needed.
    for model in ("sonnet", TARGET):
        assert (await rig.switch(model, new_chat=True))["state"] == "switched"


async def test_a_message_sent_during_a_new_chat_reaches_the_new_one(rig) -> None:
    await rig.open()
    await rig.talk("one")
    gate = rig.processes[0].close_gate = asyncio.Event()
    switching = asyncio.create_task(rig.switch(TARGET, new_chat=True))
    await rig.daemon.until(lambda: rig.session.agent is None)
    sending = asyncio.create_task(rig.send("two"))
    await asyncio.sleep(0.05)
    gate.set()
    await asyncio.gather(switching, sending)
    await rig.daemon.wait_for_state(rig.agent, "idle")
    assert rig.local.sessions[0].prompts == ["two"]


async def test_stop_named_ends_the_turn_and_nothing_else(rig) -> None:
    await rig.open()
    assert await rig.daemon.call("stop_named", name=NAME) == {}
    rig.claude.reply = silent
    await rig.send("one")
    await rig.daemon.until(lambda: rig.prompts == ["one"])
    assert await rig.daemon.call("stop_named", name=NAME) == {}
    await rig.daemon.wait_for_state(rig.agent, "idle")
    assert rig.processes[0].interrupts == 1 and not rig.processes[0].is_gone


def limit_length(rig, monkeypatch) -> None:
    """Claude takes 10 characters of instructions, as on Windows it takes only so many."""

    def refusal(spec) -> str | None:
        return "Shorten them." if len(spec.instructions or "") > 10 else None

    monkeypatch.setattr(rig.claude, "length_refusal", refusal, raising=False)


@pytest.mark.parametrize("new_chat", [True, False])
async def test_instructions_too_long_for_claude_dont_keep_it_from_a_local_model(
    rig, monkeypatch, new_chat: bool
) -> None:
    await rig.open()
    await rig.talk("one")
    limit_length(rig, monkeypatch)
    rig.set_up(instructions="Much longer words.")
    with pytest.raises(DaemonRequestError, match="Shorten them"):
        await rig.switch("opus", new_chat=True)
    await rig.switch(TARGET, new_chat=new_chat)
    await rig.daemon.until(lambda: rig.session.hold is None)
    assert rig.record.model == TARGET
    if new_chat:
        await rig.talk("two")
    assert rig.local.sessions[0].spec.instructions == "Much longer words."


async def test_a_failed_switch_goes_back_with_words_that_fit(rig, monkeypatch) -> None:
    rig.set_up(instructions="Short.")
    await rig.open()
    await rig.talk("one")
    limit_length(rig, monkeypatch)
    rig.set_up(instructions="Much longer words.")
    rig.local.on_open = lambda one: setattr(one, "start_error", RuntimeError("no server"))
    await rig.switch(TARGET)
    await rig.daemon.until(lambda: rig.session.hold is None and len(rig.claude.sessions) == 2)
    assert rig.claude.sessions[1].spec.instructions == "Short."
