"""Tests for the sleepmode MCP tools through an in-process mcp.Client, on a faked SleepMode."""

import pytest
from mcp import Client
from support.fakes import make_rig

from sleepmode.mcp_server import SERVER_NAME, SleepTools, build_server


def _text(result) -> str:
    return "".join(block.text for block in result.content)


@pytest.mark.asyncio
async def test_voice_round_trip_and_readable_errors(tmp_path) -> None:
    rig = make_rig(tmp_path)
    async with Client(build_server(SleepTools(rig.sleep_mode))) as client:
        assert client.server_info.name == SERVER_NAME == "sleepmode"
        names = [tool.name for tool in (await client.list_tools()).tools]
        bad = await client.call_tool("sleep_mode_on", {"wake_at": "25:00"})
        on = await client.call_tool("sleep_mode_on", {"wake_at": "7am"})
        status = await client.call_tool("sleep_mode_status", {})
        off = await client.call_tool("sleep_mode_off", {})

    assert names == ["sleep_mode_on", "sleep_mode_off", "sleep_mode_status"]
    assert bad.is_error and "out of range" in _text(bad)
    assert not on.is_error and "07:00" in _text(on)
    assert "PROJ-1 TV" in _text(status) and "night sky" in _text(status)
    assert not off.is_error and not rig.sleep_mode.status().state.is_asleep
