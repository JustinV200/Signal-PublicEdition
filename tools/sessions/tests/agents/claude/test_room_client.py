"""A room session stops when the CLI dropped its flag settings (one bad value drops them all)."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from claude_agent_sdk import ClaudeSDKClient

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import build_options, create_sdk_client
from claude_sessions.agents.claude.adapter import ClaudeSession
from claude_sessions.agents.claude.client import RoomClient, has_flag_settings

SENT = {"permissions": {"deny": ["Read(//**/.env)", "Bash(x) y"]}, "sandbox": {"enabled": True}}
LOADED = {"permissions": {"deny": ["Read(//**/.env)"]}, "sandbox": {"enabled": True}}


@pytest.mark.parametrize(
    ("sources", "is_loaded"),
    [
        ([None, {"source": "flagSettings", "settings": LOADED}], True),
        ([{"source": "flagSettings", "settings": None}], False),
        ([{"source": "flagSettings", "settings": {**LOADED, "permissions": {}}}], False),
        ([{"source": "flagSettings", "settings": {"permissions": LOADED["permissions"]}}], False),
        ([{"source": "policySettings", "settings": LOADED}], False),
        ([], False),
    ],
)
def test_dropped_flag_settings_are_noticed(sources: list, is_loaded: bool) -> None:
    assert has_flag_settings({"sources": sources}, SENT) is is_loaded


def _client(folder: Path, role: str) -> Any:
    """The unconnected client the adapter would use for a new session of this role."""
    session_id = "11111111-1111-4111-8111-111111111111"
    spec = LaunchSpec(folder, None, "default", session_id=session_id, role=role, agent_id="s-1")
    return create_sdk_client(build_options(spec, None))


@pytest.mark.asyncio
async def test_a_room_client_stops_unless_the_cli_loaded_its_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    assert type(_client(tmp_path, "manager")) is ClaudeSDKClient
    client = _client(tmp_path, "room_agent")
    assert type(client) is RoomClient
    stops: list[bool] = []
    reply: Any = None

    async def ask(request: dict[str, Any]) -> Any:
        assert request == {"subtype": "get_settings"}
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def connect(self: Any, prompt: Any = None) -> None:
        self._query = SimpleNamespace(_send_control_request=ask)

    async def disconnect(self: Any) -> None:
        stops.append(True)

    monkeypatch.setattr(ClaudeSDKClient, "connect", connect)
    monkeypatch.setattr(ClaudeSDKClient, "disconnect", disconnect)

    reply = {"sources": []}
    with pytest.raises(RuntimeError, match="safety settings"):
        await client.connect()
    reply = OSError("gone")
    with pytest.raises(OSError, match="gone"):
        await client.connect()
    assert stops == [True, True]

    # One rule the CLI skipped is only logged.
    loaded = json.loads(client.options.settings)
    skipped = loaded["permissions"]["deny"].pop()
    reply = {"sources": [{"source": "flagSettings", "settings": loaded}]}
    await client.connect()
    assert len(stops) == 2 and skipped in caplog.text


@pytest.mark.asyncio
async def test_room_prompts_are_verbatim_but_compact_and_clear_still_run(tmp_path: Path) -> None:
    """The CLI runs no /command from a verbatim message, so those two are sent as normal ones."""
    client = _client(tmp_path, "room_agent")
    written: list[dict[str, Any]] = []

    async def write(line: str) -> None:
        written.append(json.loads(line))

    client._query = SimpleNamespace(track_prompt=lambda message: message)
    client._transport = SimpleNamespace(write=write)
    session = ClaudeSession(client)

    await session.send("@secret.txt ultrathink")
    await session.compact()
    await session.clear()
    await session.send("/context")

    assert [message.get("client_composed", False) for message in written] == [
        True,
        False,
        False,
        True,
    ]
