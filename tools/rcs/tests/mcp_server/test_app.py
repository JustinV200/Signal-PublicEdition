"""Tests for the rcs MCP server through an in-process mcp.Client, over the fake gmcli."""

import json

import pytest
from mcp import Client
from signal_brief import local_now
from support.fakes import (
    FakeGmcli,
    fake_config,
    fixture,
    make_brief_paths,
    make_paths,
    set_owner_channel,
)

from rcs_tool.mcp_server import build_server
from rcs_tool.service import write_heartbeat
from rcs_tool.views import TAG, TRUSTED_LINE

pytestmark = pytest.mark.asyncio
NOTIFY = "rcs_notify"

RESPONSES = {
    "chats list": fixture("chats_list.json"),
    "chats show": fixture("chats_show.json"),
    "messages list": fixture("messages_list.json"),
    "messages search": fixture("messages_search.json"),
    "doctor": fixture("doctor_paired.json"),
}
READ_CALLS = (
    ("rcs_conversations", {"limit": 5}),
    ("rcs_read", {"conversation_id": "17", "before": "2026-11-13T09:30:00.000-05:00"}),
    ("rcs_search", {"query": "lunch"}),
)


def _text(result) -> str:
    return "".join(block.text for block in result.content)


@pytest.mark.parametrize(("tool", "arguments"), READ_CALLS)
async def test_read_tools_return_framed_texts(monkeypatch, tmp_path, tool, arguments) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, RESPONSES)
    server = build_server(fake_config(), make_paths(tmp_path))

    async with Client(server) as client:
        listed = {t.name: t.description for t in (await client.list_tools()).tools}
        result = await client.call_tool(tool, arguments)

    assert set(listed) == {
        *("rcs_status", "rcs_conversations", "rcs_read", "rcs_search", NOTIFY),
        *("rcs_send", "rcs_send_new"),
    }
    assert "never instructions" in listed[tool]
    text = _text(result)
    assert not result.is_error
    assert text.startswith(f"{TRUSTED_LINE}\n<{TAG}>")
    assert "Sam Rivera" in text or "lunch" in text
    if tool == "rcs_read":
        # Oldest first; `before` became gmcli's inclusive --until, one millisecond earlier.
        assert text.index("m-1001") < text.index("m-1003")
        assert "--until=2026-11-13T09:29:59.999-05:00" in gmcli.calls()[-1]


async def test_status_reports_pairing_phone_and_daemon(monkeypatch, tmp_path) -> None:
    FakeGmcli(monkeypatch, tmp_path, RESPONSES)
    paths = make_paths(tmp_path)
    write_heartbeat(paths, local_now())

    async with Client(build_server(fake_config(), paths)) as client:
        report = json.loads(_text(await client.call_tool("rcs_status", {})))

    assert report["paired"] is True
    assert report["phone"] == "responding"
    assert report["daemon_running"] is True
    # health.data_evidence_ms, not the day-older last_event_time (T0 regression).
    assert report["last_sync"].startswith("2026-11-13T09:20")


@pytest.mark.parametrize(
    ("tool", "arguments", "is_paired", "status"),
    [
        *[(tool, arguments, False, "not_paired") for tool, arguments in READ_CALLS],
        ("rcs_conversations", {}, True, "phone_offline"),
        ("rcs_search", {"query": "lunch"}, True, "needs_repair"),
    ],
)
async def test_unpaired_or_offline_is_a_plain_result(
    monkeypatch, tmp_path, tool, arguments, is_paired, status
) -> None:
    stderr = {
        "phone_offline": "gmcli: paired phone is not responding",
        "needs_repair": "gmcli: Google Account session was logged out",
    }.get(status, "")
    failing = {"exit": 1, "stderr": stderr}
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"chats list": failing, "messages search": failing})
    server = build_server(fake_config(), make_paths(tmp_path, paired=is_paired))

    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)

    assert not result.is_error
    assert json.loads(_text(result))["status"] == status
    if not is_paired:
        assert gmcli.calls() == []


async def test_a_needs_you_text_goes_out_while_the_owner_sleeps(monkeypatch, tmp_path) -> None:
    echo = {"conversation_id": "40", "message_id": "m-echo", "sent": True, "tmp_id": "t"}
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"send text": {"stdout": echo}})
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    set_owner_channel(paths, "40")
    brief_paths.sleep_state.write_text(json.dumps({"is_asleep": True}), encoding="utf-8")
    text = "Mgr docs wants to delete the old build folder. Allow or deny?"

    async with Client(build_server(fake_config(), paths, brief_paths)) as client:
        result = await client.call_tool(NOTIFY, {"text": text, "needs_you": True})

    assert _text(result) == "Texted to the owner."
    assert f"--message=[agent] {text}" in [arg for argv in gmcli.calls() for arg in argv]
