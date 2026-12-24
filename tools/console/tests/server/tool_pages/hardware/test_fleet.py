"""The Fleet provider: `fleet devices --json` plus the paired phones, and what it never sends."""

import json
import time
from datetime import datetime

import pytest
from fakes.chamber_cli_kit import ChamberCli

from signal_console.server.tool_pages import (
    ActivityLog,
    ProviderContext,
    ToolActivity,
    ToolReadError,
)
from signal_console.server.tool_pages.hardware import fleet
from signal_console.server.tool_pages.read_cache import MinuteCache
from signal_console.setup_cli import SetupRunner

PROVIDER = fleet.PROVIDER
DEVICES = {
    "devices": [
        {
            "name": "desk-pc",
            "os": "windows",
            "online": True,
            "last_seen": None,
            "this_pc": True,
            "phone": False,
        },  # fmt: skip
        {
            "name": "pixel",
            "os": "android",
            "online": False,
            "last_seen": "2026-12-18T10:00:00Z",
            "this_pc": False,
            "phone": True,
        },  # fmt: skip
    ]
}
DIGEST = "d" * 64
HOST = "desk-pc.tail1234.ts.net"
LOGIN = "owner@example.com"


@pytest.fixture
def ctx(tmp_path, console) -> ProviderContext:
    PROVIDER._cache = MinuteCache()
    return ProviderContext(
        repo_root=tmp_path,
        setup=SetupRunner(["unused"], tmp_path),
        daemon=console.services.daemon,
        activity=ToolActivity(ActivityLog(tmp_path / "activity"), "fleet"),
        now=lambda: datetime(2026, 12, 23, 12, 0).astimezone(),
    )


@pytest.fixture
def cli(monkeypatch, tmp_path):
    folder = tmp_path / "cli"
    folder.mkdir()
    found = ChamberCli(monkeypatch, folder, fleet)
    found.canned("devices", DEVICES)
    return found


def _state(tmp_path, **files):
    folder = tmp_path / "tools" / "console" / ".state"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        if isinstance(text, bytes):
            (folder / name).write_bytes(text)
        else:
            (folder / name).write_text(text, encoding="utf-8")


def _pair_files(tmp_path, devices=None):
    now = time.time()
    phone = {"label": "Pixel", "digest": DIGEST, "paired_at": now - 3 * 86400, "last_used_at": now}
    _state(
        tmp_path,
        **{
            "remote.json": json.dumps({"host": HOST, "login": LOGIN}),
            "remote-devices.json": json.dumps({"devices": devices or [phone]}),
        },
    )


async def test_a_good_read_has_the_devices_and_no_private_field(cli, ctx, tmp_path):
    _pair_files(tmp_path)
    view = await PROVIDER.view(ctx)
    assert view["devices"] == DEVICES["devices"]
    access = view["phone_access"]
    assert access["on"] is True and [p["label"] for p in access["phones"]] == ["Pixel"]
    sent = json.dumps(view)
    assert DIGEST not in sent and HOST not in sent and LOGIN not in sent
    assert cli.calls("devices") == [["devices", "--json"]]


async def test_phone_access_off_when_there_is_no_config(cli, ctx):
    view = await PROVIDER.view(ctx)
    assert view["phone_access"] == {"on": False, "phones": []}


async def test_a_refusal_carries_the_commands_words_and_fix(cli, ctx):
    refusal = {"words": "Tailscale is signed out", "fix": "Sign in again."}
    cli.canned("devices", refusal, exit_code=1)
    with pytest.raises(ToolReadError) as caught:
        await PROVIDER.view(ctx)
    assert caught.value.words == "Tailscale is signed out"
    assert caught.value.fix == f"Sign in again. {fleet.HELD_WORDS}"


@pytest.mark.parametrize(
    "files",
    [
        {"remote.json": '{"host": "bad", "login": "typed@example.com"}'},
        {"remote.json": b"\xff\xfe{"},
        {
            "remote.json": json.dumps({"host": HOST, "login": LOGIN}),
            "remote-devices.json": b"\xff\xfe{",
        },
        {
            "remote.json": json.dumps({"host": HOST, "login": LOGIN}),
            "remote-devices.json": "not json",
        },
    ],
)
async def test_an_unreadable_phone_file_keeps_the_devices(cli, ctx, tmp_path, files):
    _state(tmp_path, **files)
    view = await PROVIDER.view(ctx)
    assert len(view["devices"]) == 2
    error = view["phone_access"]["error"]
    assert set(view["phone_access"]) == {"error"} and "typed@example.com" not in error
    assert ("remote-devices.json" in error) == ("remote-devices.json" in files)
    assert "disable" not in error or "remote-devices.json" not in files  # the right fix for each


async def test_a_failing_command_shows_fixed_words_not_its_stderr(cli, ctx):
    cli.canned("devices", None, exit_code=1, stderr="node key abc123 for secret-host")
    (cli.folder / "devices.json").unlink()
    with pytest.raises(ToolReadError) as caught:
        await PROVIDER.view(ctx)
    assert "abc123" not in caught.value.words + (caught.value.fix or "")
