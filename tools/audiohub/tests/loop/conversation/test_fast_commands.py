"""End-to-end tests of the fast path in the hub: fixed commands are done locally, never by main."""

import pytest

from audiohub.loop.conversation.fast_commands import CLEARED_TEXT


@pytest.mark.asyncio
async def test_pause_the_music_is_done_by_the_hub_and_never_reaches_main(fakes, make_hub):
    async with make_hub() as hub:
        hub.cli_output = "Paused.\n"
        hub.hearing.hear("Claude, pause the music.")
        await fakes.wait_until(lambda: "Paused." in hub.spoken)
        hub.hearing.hear("Claude, what's on today?")
        await fakes.wait_until(lambda: "You said" in hub.spoken)
    assert hub.relay.requests == ["what's on today?"]
    assert [argv[-3:] for argv in hub.cli_calls] == [["audiohub", "music", "pause"]]


@pytest.mark.asyncio
async def test_new_clears_main(fakes, make_hub):
    async with make_hub() as hub:
        hub.hearing.hear("Claude, start over.")
        await fakes.wait_until(lambda: CLEARED_TEXT in hub.spoken)
    assert (hub.relay.clear_count, hub.relay.requests, hub.cli_calls) == (1, [], [])
