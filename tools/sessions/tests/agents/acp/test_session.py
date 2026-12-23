"""AcpSession against the scripted agent: turns, refusals, overruns, the things it drops."""

import asyncio
from pathlib import Path

import psutil
import pytest
from support.acp_harness import Run, do, only_new_processes

from claude_sessions.agents.acp import conversation
from claude_sessions.agents.acp.turn import (
    COMPACT_FAILED,
    KEPT_REFUSING,
    NOT_STOPPED,
    OVERRUN_PROMPT,
    REFUSED_PROMPT,
)
from claude_sessions.agents.acp.watch import MODEL_GONE, WONT_STOP
from claude_sessions.agents.events import (
    AssistantText,
    Compacted,
    SessionIdentified,
    TextDelta,
    ToolUse,
    TurnEnded,
)
from claude_sessions.daemon.session.errors import SessionError

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _own_processes(monkeypatch):
    only_new_processes(monkeypatch)


async def _gone(pid: int) -> bool:
    for _ in range(100):
        if not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
            return True
        await asyncio.sleep(0.05)
    return False


async def test_turn_streams_and_ends(tmp_path: Path):
    async with Run(tmp_path) as run:
        end = await run.turn([{"say": "one "}, {"say": "two"}, {"tool": "c1"}, {"say": "done"}])
        assert (end.is_error, end.final_text) == (False, "done")
        kinds = (TextDelta, AssistantText, ToolUse)
        seen = [event for event in run.events if isinstance(event, kinds)]
        assert [type(event) for event in seen] == [
            TextDelta,
            TextDelta,
            AssistantText,
            ToolUse,
            TextDelta,
            AssistantText,
        ]
        assert seen[2].text == "one two"
        assert (seen[3].name, seen[3].input) == ("shell", {"a": 1})
        identified = [event for event in run.events if isinstance(event, SessionIdentified)]
        assert identified[0].session_id == end.session_id


async def test_refusal_gets_follow_up_then_fails_after_three(tmp_path: Path):
    async with Run(tmp_path, answer=False) as run:
        end = await run.turn(*[[{"ask": [{}]}]] * 5)
        assert (end.is_error, end.error_detail) == (True, KEPT_REFUSING)
        assert run.prompts()[1:] == [REFUSED_PROMPT] * 3
        assert run.outcomes() == ["no"] * 4


async def test_interrupt_between_refusal_and_follow_up(tmp_path: Path, monkeypatch):
    async with Run(tmp_path, answer=False) as run:
        chat = run.session._chat

        async def settle_and_interrupt():  # Lands after the reply, before the follow-up.
            await run.session.interrupt()

        monkeypatch.setattr(chat.watch, "settle", settle_and_interrupt)
        end = await run.turn([{"ask": [{}]}], [{"say": "more work"}])
        assert (end.is_error, end.error_detail) == (True, "Interrupted.")
        assert len(run.prompts()) == 1


async def test_refusing_one_call_cancels_the_other_card(tmp_path: Path):
    async with Run(tmp_path) as run:
        await run.session.send(do([{"ask": [{}, {}]}, {"say": "x"}], [{"say": "ok"}]))
        await run.until(lambda: len(run.cards) == 2)
        run.cards[0].set_result(False)
        end = await run.turn_end()
        assert (end.is_error, end.final_text, run.open_cards) == (False, "ok", 0)
        assert run.cards[1].cancelled()
        assert sorted(run.outcomes()) == ["cancelled", "no"]


async def test_late_allow_does_nothing(tmp_path: Path):
    """An owner's Allow that arrives as the reply does is not sent."""
    async with Run(tmp_path) as run:
        await run.session.send(do([{"cancel": True}]))
        await run.until(lambda: run.prompts())
        turn = run.session._chat.turn
        card = run.session._chat.on_request(
            "session/request_permission",
            {
                "sessionId": turn.session_id,
                "toolCall": {"title": "Bash"},
                "options": [{"optionId": "once", "kind": "allow_once"}],
            },
            99,
        )
        replying = asyncio.create_task(card)
        await run.until(lambda: run.cards)
        run.cards[0].set_result(True)
        await asyncio.sleep(0)  # The gate has said yes; the reply isn't written yet.
        run.session._chat.asks.cancel()
        assert (await replying) == {"outcome": {"outcome": "cancelled"}}
        await run.session.interrupt()
        await run.turn_end()


async def test_only_once_options_and_stray_requests_refused(tmp_path: Path):
    async with Run(tmp_path, answer=True) as run:
        always = [{"optionId": "always", "kind": "allow_always"}]
        # A repeated request id: no second card.
        await run.turn([{"ask": [{"id": "a"}]}, {"ask": [{"id": "a"}]}])
        await run.turn([{"ask": [{"session": "ses_other"}]}])
        assert (run.outcomes(), len(run.cards)) == (["once", "no", "no"], 1)
        # The owner says yes, but only allow_always is offered.
        await run.turn([{"ask": [{"options": always}]}], [])
        assert (run.outcomes()[-1], len(run.cards)) == ("cancelled", 2)
        await run.turn([{"after": [{"ask": [{}]}]}])  # Asked after the turn.
        await run.until(lambda: len(run.outcomes()) == 5)
        assert (run.outcomes()[-1], len(run.cards)) == ("no", 2)


async def test_overrun_command_stopped_and_turn_ends_once(tmp_path: Path):
    async with Run(tmp_path) as run:
        end = await run.turn([{"overrun": "marked"}], [{"say": "carried on"}])
        assert (end.is_error, end.final_text) == (False, "carried on")
        assert run.prompts()[1] == OVERRUN_PROMPT
        ((_, pid),) = run.spawned()
        assert await _gone(pid)
        await asyncio.sleep(0.2)
        assert len(run.ends) == 1


async def test_command_that_cannot_be_stopped_fails_the_turn(tmp_path: Path):
    async with Run(tmp_path) as run:
        end = await run.turn([{"overrun": "unmarked"}, {"cancel": True}])
        ((_, pid),) = run.spawned()
        try:
            assert end.error_detail == WONT_STOP and psutil.pid_exists(pid)  # Not ours: left.
        finally:
            psutil.Process(pid).kill()  # The fake started it for this test.


async def test_stray_text_does_not_set_working(tmp_path: Path):
    async with Run(tmp_path) as run:
        await run.turn([{"other": "not yours"}, {"after": [{"say": "stray"}, {"tool": "late"}]}])
        await asyncio.sleep(0.3)
        assert not [e for e in run.events if isinstance(e, TextDelta | AssistantText | ToolUse)]
        assert run.session._chat.watch._commands == {}


# A command would skip the daemon's model rules: "/model" on a live agent keeps its tools.
# U+FEFF is here because OpenCode trims it and Python doesn't.
@pytest.mark.parametrize("lead", ["  ", "\ufeff", " \ufeff\n\ufeff "])
async def test_slash_text_is_plain(tmp_path: Path, lead: str):
    async with Run(tmp_path) as run:
        await run.session.send(f"{lead}/model local/example-abliterated")
        await run.turn_end()
        (sent,) = run.prompts()
        assert sent.startswith("Message: ") and sent.endswith("/model local/example-abliterated")


async def test_third_retry_fails_turn(tmp_path: Path):
    async with Run(tmp_path) as run:
        assert not (await run.turn([{"retry": 2}])).is_error
        end = await run.turn([{"retry": 3}, {"cancel": True}])
        assert end.error_detail == MODEL_GONE


async def test_failed_compaction_is_a_failed_turn(tmp_path: Path):
    async with Run(tmp_path) as run:
        for number, status in enumerate(("failed", None, "completed"), start=1):
            await run.turn([{"compaction": status}])
            await run.session.compact()
            end = await run.turn_end(number * 2)
            is_failed = status != "completed"
            assert (end.is_error, end.error_detail) == (
                is_failed,
                COMPACT_FAILED if is_failed else None,
            )
        assert [e for e in run.events if isinstance(e, Compacted)] == [Compacted("manual")]


async def test_clear_and_model_switch(tmp_path: Path):
    async with Run(tmp_path) as run:
        first = await run.turn([])
        await run.session.set_model("other")
        assert run.session._spec.model == "other"  # What its tool gate goes by.
        await run.session.clear()
        cleared = await run.turn_end(2)
        assert not cleared.is_error and cleared.session_id != first.session_id
        values = [
            (m["params"]["sessionId"], m["params"]["value"])
            for m in run.received()
            if m.get("method") == "session/set_config_option"
        ]
        assert values == [(first.session_id, "fake/other"), (cleared.session_id, "fake/other")]


@pytest.mark.parametrize(
    ("steps", "words"),
    [
        ([{"error": "model exploded"}], "model exploded"),
        ([{"exit": 3}], "fake agent is dying"),
        ([{"broken": True}], "unreadable"),
        ([{"reply": "max_tokens"}], "max_tokens"),
        ([{"reply": "cancelled"}], "stopped by itself"),
    ],
)
async def test_a_bad_end_is_one_failed_turn_in_words(tmp_path: Path, steps: list, words: str):
    async with Run(tmp_path) as run:
        end = await run.turn(steps)
        await asyncio.sleep(0.2)
        assert end.is_error and words in end.error_detail
        assert [e for e in run.events if isinstance(e, TurnEnded)] == [end]
        # An agent that went away says so in the turn's own words; a live one says nothing.
        assert run.death in (None, end.error_detail)
        assert (run.death is None) == ({"exit", "broken"}.isdisjoint(steps[0]))


async def test_hung_start_times_out(tmp_path: Path):
    run = Run(tmp_path, start={"hang": ["initialize"], "child": True}, timeout_s=1.0)
    with pytest.raises(SessionError, match="didn't start in time"):
        await run.session.start()
    await run.session.close()
    assert run.left() == []


async def test_resume_with_unsaved_id_says_so(tmp_path: Path):
    async with Run(tmp_path, resume="1234-not-an-agent-id") as run:
        await run.turn([])
        texts = [e.text for e in run.events if isinstance(e, AssistantText)]
        assert texts == ["The earlier conversation wasn't saved, so this is a new one."]
    refused = Run(tmp_path, start={"refuse": ["session/resume"]}, resume="ses_gone")
    with pytest.raises(SessionError, match="no such thing"):
        await refused.session.start()
    assert not [m for m in refused.received() if m.get("method") == "session/new"]
    await refused.session.close()


@pytest.mark.parametrize("why", ["interrupt", "retries", "wont_stop"])
async def test_an_agent_that_ignores_a_cancel_is_closed(tmp_path: Path, monkeypatch, why: str):
    monkeypatch.setattr(conversation, "CANCEL_GRACE_S", 0.5)
    steps = {"retries": [{"retry": 3}], "wont_stop": [{"overrun": "nopid"}]}.get(why, [])
    async with Run(tmp_path, start={"deaf": True}) as run:
        await run.session.send(do([*steps, {"cancel": True}]))
        await run.until(lambda: run.prompts())
        if why == "interrupt":
            await run.session.interrupt()
        end = await run.turn_end()
        await run.until(lambda: run.death)
        assert (end.error_detail, run.death, run.left()) == (NOT_STOPPED, NOT_STOPPED, [])
        assert len(run.ends) == 1
    async with Run(tmp_path, resume=end.session_id) as again:
        assert not (await again.turn([])).is_error


async def test_nothing_is_asked_once_signal_has_given_up(tmp_path: Path):
    async with Run(tmp_path, answer=True, start={"deaf": True}) as run:
        await run.turn([{"retry": 3}, {"ask": [{}]}])
        assert (run.cards, run.outcomes()) == ([], ["cancelled"])


async def test_no_turn_starts_once_the_agent_is_gone(tmp_path: Path):
    """Before the exit watcher finishes, too: that turn's end would be lost behind events()' end."""
    async with Run(tmp_path) as run:
        await run.turn([{"after": [{"exit": 0}]}])
        await run.session._chat.peer.wait_closed()
        with pytest.raises(SessionError, match="isn't running"):
            await run.session.compact()


async def test_close_leaves_no_process(tmp_path: Path):
    async with Run(tmp_path, start={"child": True}) as run:
        await run.session.send(do([{"child": "setsid"}, {"ask": [{}]}]))
        await run.until(lambda: run.cards)
        await run.session.close()
        assert run.left() == [] and run.open_cards == 0 and len(run.ends) == 1
        assert len(run.spawned()) == 2
