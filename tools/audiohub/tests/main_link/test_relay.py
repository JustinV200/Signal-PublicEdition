"""Tests for MainRelay with a fake sessions daemon: reply, failed turn, interrupt, other turns."""

import asyncio

import pytest

from audiohub.main_link import (
    DaemonClient,
    DaemonError,
    MainRelay,
    ReplyText,
    TurnDone,
    TurnStalledError,
)

WHOLE = "Two meetings. The first is at ten. Then"


async def _ask(relay: MainRelay, text: str = "what's on today?") -> list:
    return [item async for item in relay.ask(text)]


@pytest.mark.asyncio
async def test_main_reply_is_spoken_by_sentence_and_other_turns_are_ignored(daemon):
    ev, ours, other = daemon.event, daemon.OUR_TURN, daemon.OTHER_TURN
    daemon.after_send = [
        ev("delta", other, message_id="m0", part=0, text="Another channel's reply. "),
        ev("delta", None, message_id="m9", part=0, text="A turn main began itself. "),
        ev("delta", ours, message_id="m1", part=0, text="Two meetings. The first"),
        ev("state", other, state="idle", error=None),  # another turn ending isn't ours
        ev("delta", ours, message_id="m1", part=0, text=" is at ten. Then"),
        ev("message", ours, message_id="m1", part=0, text=WHOLE, interrupted=False),
        ev("delta", ours, agent="s-manager1", message_id="m2", part=0, text="A manager. "),
        ev("state", ours, state="idle", error=None),
    ]
    items = await _ask(MainRelay(daemon.client))
    assert items[:-1] == [
        ReplyText("Two meetings."),
        ReplyText("The first is at ten."),
        ReplyText("Then"),
    ]
    assert isinstance(items[-1], TurnDone) and not items[-1].is_error
    assert daemon.calls[1:] == [
        ("ensure_main", {}),
        ("send", {"id": daemon.MAIN_ID, "prompt": "what's on today?"}),
    ]


@pytest.mark.parametrize("ending", ["error", "dropped"])
@pytest.mark.asyncio
async def test_a_failed_or_dropped_turn_ends_with_an_error(daemon, ending):
    ev, ours = daemon.event, daemon.OUR_TURN
    cut = ev("message", ours, message_id="m1", part=0, text="Half a sent", interrupted=True)
    end = (
        ev("state", ours, state="error", error="the CLI exited")
        if ending == "error"
        else ev("dropped", None, turn_ids=[ours], reason="crashed")
    )
    daemon.after_send = [ev("delta", ours, message_id="m1", part=0, text="Half a sent"), cut, end]
    items = await _ask(MainRelay(daemon.client))
    assert len(items) == 1 and items[0].is_error  # the cut-off text isn't spoken


@pytest.mark.asyncio
@pytest.mark.parametrize("during_subscribe", [False, True])
async def test_stop_waits_for_a_queued_turn_to_start_so_other_turns_are_not_stopped(
    daemon, monkeypatch, during_subscribe
):
    # Regression (during_subscribe): a stop landing while the relay is still
    # subscribing used to be dropped, because the turn didn't count as open yet.
    if during_subscribe:
        subscribe = daemon.client.subscribe

        async def slow_subscribe(client):
            await asyncio.sleep(0.1)
            return await subscribe(client)

        monkeypatch.setattr(daemon.client, "subscribe", slow_subscribe)
    ev, ours, other = daemon.event, daemon.OUR_TURN, daemon.OTHER_TURN
    daemon.sent = {"turn_id": ours, "queued": True}
    daemon.after_send = [ev("delta", other, message_id="m0", part=0, text="Busy elsewhere")]
    relay = MainRelay(daemon.client)
    asking = asyncio.create_task(_ask(relay))
    if during_subscribe:
        await asyncio.sleep(0.03)
        await relay.interrupt()
    while "send" not in daemon.ops:
        await asyncio.sleep(0.005)
    await asyncio.sleep(0.02)
    await relay.interrupt()
    assert "interrupt" not in daemon.ops  # main's other turn keeps running
    daemon.publish(ev("state", ours, state="working", error=None))
    while "interrupt" not in daemon.ops:
        await asyncio.sleep(0.005)
    assert daemon.calls[-1] == ("interrupt", {"id": daemon.MAIN_ID})
    daemon.publish(ev("state", ours, state="idle", error=None))
    assert (await asyncio.wait_for(asking, 2.0))[-1].duration_s >= 0


@pytest.mark.asyncio
async def test_a_turn_with_no_events_from_main_stalls_even_if_others_are_busy(daemon):
    async def chatter():  # another agent's events must not keep main's lost turn alive
        while True:
            daemon.publish(daemon.event("delta", None, agent="s-other", text="x"))
            await asyncio.sleep(0.01)

    busy = asyncio.create_task(chatter())
    try:
        with pytest.raises(TurnStalledError):
            await _ask(MainRelay(daemon.client, stall_timeout_s=0.1))
    finally:
        busy.cancel()


@pytest.mark.asyncio
async def test_an_undecodable_token_file_is_a_daemon_error(tmp_path):
    (tmp_path / "token").write_bytes(bytes([0xFF]))
    with pytest.raises(DaemonError, match="token file"):
        await DaemonClient(tmp_path).call("ensure_main")
