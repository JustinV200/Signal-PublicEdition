import asyncio
import logging
from pathlib import Path

import pytest
from support.codex_harness import do

from claude_sessions.agents.adapter import LaunchSpec
from claude_sessions.agents.codex.words import INTERRUPTED, NOT_SAVED_TEXT, NOT_STOPPED
from claude_sessions.agents.events import AssistantText, Compacted, SessionIdentified
from claude_sessions.approvals import PermissionModeError
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import marked_processes
from claude_sessions.roles import RoomPolicy

pytestmark = pytest.mark.asyncio


async def test_stop_before_turn_started_is_kept(make_codex):
    codex = make_codex(wait=["turn/started"])
    await codex.start()
    await codex.session.send(do({"command": {}}, {"say": "done"}))
    await codex.until(lambda: codex.received("turn/start"))
    await asyncio.sleep(0.2)
    await codex.session.interrupt()
    assert not codex.received("turn/interrupt")  # Codex would refuse it and run on.
    Path(f"{codex.log}.go").touch()
    ended = await codex.ended()
    assert ended.error_detail == INTERRUPTED
    assert len(codex.received("turn/interrupt")) == 1
    assert not codex.ran() and len(codex.ends()) == 1


async def test_stop_before_send_sends_nothing(codex):
    await codex.session.send(do({"command": {}}))
    await codex.session.interrupt()  # The turn's task hasn't run yet.
    ended = await codex.ended()
    assert ended.error_detail == INTERRUPTED
    assert not codex.received("turn/start") and not codex.received("turn/interrupt")


async def test_stop_while_a_card_is_open(codex):
    codex.verdict = asyncio.Event()
    await codex.session.send(do({"command": {}}, {"command": {}}))
    await codex.until(lambda: codex.calls)
    await codex.session.interrupt()
    codex.verdict.set()  # A late Allow.
    assert (await codex.ended()).error_detail == INTERRUPTED
    assert not codex.ran() and len(codex.calls) == 1


async def test_ignored_stop_closes_process(make_codex):
    codex = make_codex(deaf=True, stop_grace_s=0.3)
    await codex.start()
    await codex.session.send(do({"cancel": True}))
    await codex.until(lambda: codex.received("turn/start"))
    await asyncio.sleep(0.2)
    await codex.session.interrupt()
    assert (await codex.ended()).error_detail == NOT_STOPPED
    await codex.until(lambda: not marked_processes({codex.agent_id}))
    with pytest.raises(SessionError):
        await codex.session.send("again")


@pytest.mark.parametrize("phase", ["initialize", "account/read", "model/list", "thread/start"])
async def test_close_during_start(make_codex, phase):
    codex = make_codex(wait=[phase])
    starting = asyncio.create_task(codex.session.start())
    await codex.until(lambda: codex.received(phase))
    await codex.session.close()
    with pytest.raises(SessionError):
        await starting
    assert not marked_processes({codex.agent_id})


async def test_close_before_the_spawn(make_codex):
    codex = make_codex()
    starting = asyncio.create_task(codex.session.start())
    await asyncio.sleep(0)
    await codex.session.close()
    with pytest.raises(SessionError):
        await starting
    assert not marked_processes({codex.agent_id})


async def test_close_in_a_turn_ends_it_once(codex):
    await codex.session.send(do({"cancel": True}))
    await codex.until(lambda: codex.received("turn/start"))
    await codex.session.close()
    await codex.ended()
    assert len(codex.ends()) == 1 and codex.ends()[0].is_error


async def test_skipped_question_goes_on(codex):
    question = {"id": "q0", "header": "H", "question": "Which?", "options": [{"label": "A"}]}
    secret = {"id": "q1", "header": "H", "question": "Password?", "isSecret": True}
    ended = await codex.turn({"question": [question, secret]}, {"say": "after"})
    assert (ended.is_error, ended.final_text) == (False, "after")
    assert codex.replies() == [{"answers": {}}]
    assert [q.text for q in codex.asked] == ["Which?"]
    codex.answers = {"Which?": "A"}
    await codex.turn({"question": [question]})
    assert codex.replies()[-1] == {"answers": {"q0": {"answers": ["A"]}}}


async def test_unsaved_thread_starts_new_and_says_so(make_codex):
    codex = make_codex(spec={"resume": "0190a000-0000-4000-8000-000000000000"})
    await codex.start()
    await codex.until(lambda: codex.of(AssistantText))
    assert codex.of(AssistantText)[0].text == NOT_SAVED_TEXT
    assert codex.received("thread/start")
    assert codex.of(SessionIdentified)[0].session_id != codex.spec.resume


@pytest.mark.parametrize(
    "error,words",
    [
        ("thread 1 already has an active writer", "Another Codex process still has"),
        ("something else broke", "Codex failed at thread/resume: something else broke"),
    ],
)
async def test_other_resume_errors_fail_in_words(make_codex, error, words):
    codex = make_codex(spec={"resume": "abc"}, resume_error=error)
    with pytest.raises(SessionError, match=words):
        await codex.start()
    assert not codex.received("thread/start")


async def test_signed_out_in_words(make_codex):
    codex = make_codex(signed_out=True)
    with pytest.raises(SessionError, match=r"Codex is signed out\. Run `CODEX_HOME=") as raised:
        await codex.start()
    assert f"{codex.adapter.home} codex login" in str(raised.value)
    assert not codex.received("thread/start")


@pytest.mark.parametrize(
    "info,words",
    [
        ("unauthorized", "Codex is signed out."),
        ("usageLimitExceeded", "Codex's usage limit is reached."),
        ("serverOverloaded", "it serverOverloaded"),
    ],
)
async def test_signed_out_mid_turn(codex, info, words):
    ended = await codex.turn({"fail": info})
    assert ended.is_error and ended.error_detail.startswith(words)
    assert ended.session_total_cost_usd is None


async def test_the_process_dying_ends_the_turn_once(codex):
    ended = await codex.turn({"exit": 3})
    assert ended.is_error and len(codex.ends()) == 1
    await codex.until(lambda: codex.error is not None)


async def test_room_and_plan_mode_refused(make_codex):
    codex = make_codex()
    spec = dict(codex.spec.__dict__)
    room = RoomPolicy.__new__(RoomPolicy)
    for changed in ({"role": "room_agent"}, {"role": "room_request"}, {"room": room}):
        with pytest.raises(SessionError, match="Rooms can't run on Codex"):
            codex.adapter.open(LaunchSpec(**spec | changed), codex.decide, codex.ask)
    with pytest.raises(PermissionModeError, match="Plan mode can't run on Codex"):
        planned = LaunchSpec(**spec | {"permission_mode": "plan"})
        codex.adapter.open(planned, codex.decide, codex.ask)
    await codex.start()
    with pytest.raises(PermissionModeError):
        await codex.session.set_permission_mode("plan")
    await codex.session.set_permission_mode("acceptEdits")


async def test_unknown_flag_in_words(make_codex):
    codex = make_codex(unknown_flag="view_image")
    with pytest.raises(SessionError, match="Unknown feature flag: view_image"):
        await codex.start()


async def test_account_reply_not_logged(make_codex, caplog):
    caplog.set_level(logging.DEBUG)
    codex = make_codex()
    await codex.start()
    await codex.turn({"say": "hi"})
    await codex.adapter.status(is_fresh=True)
    assert "owner@example.com" not in caplog.text


async def test_unknown_model_refused_at_start_and_switch(make_codex):
    with pytest.raises(SessionError, match="Codex doesn't offer gpt-nope"):
        await make_codex(spec={"model": "gpt-nope"}).start()
    codex = make_codex()
    await codex.start()
    with pytest.raises(SessionError, match="Codex doesn't offer gpt-nope"):
        await codex.session.set_model("gpt-nope")
    await codex.session.set_model("gpt-6.2-terra")
    await codex.turn({"say": "hi"})
    assert codex.received("turn/start")[-1]["model"] == "gpt-6.2-terra"
    await codex.session.clear()
    await codex.ended(1)
    assert codex.received("thread/start")[-1]["model"] == "gpt-6.2-terra"


async def test_a_second_turn_is_refused(codex):
    await codex.session.send(do({"cancel": True}))
    with pytest.raises(SessionError, match="A turn is already running"):
        await codex.session.send("again")


async def test_compact_and_clear(codex):
    first = codex.of(SessionIdentified)[0].session_id
    await codex.session.compact()
    assert not (await codex.ended()).is_error
    assert [c.trigger for c in codex.of(Compacted)] == ["manual"]
    await codex.session.clear()
    ended = await codex.ended(1)
    assert not ended.is_error and ended.session_id != first
    assert codex.of(SessionIdentified)[-1].session_id == ended.session_id


async def test_clear_with_a_rule_planted_removes_it_first(codex):
    (codex.adapter.home / "rules").mkdir()
    await codex.session.clear()
    await codex.ended()
    assert not (codex.adapter.home / "rules").exists()


async def test_status(make_codex):
    codex = make_codex()
    status = await codex.adapter.status()
    assert status == (True, ("gpt-6.2-sol", "gpt-6.2-terra"), None)
    out = make_codex(signed_out=True)
    status = await out.adapter.status()
    assert status.is_signed_in is False
    assert status.problem.startswith("Not signed in. Run `CODEX_HOME=")
    assert status.problem.endswith("then press Check again.")
