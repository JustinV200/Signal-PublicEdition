"""The Sleep mode provider: the status CLI plus the lighting files, and its activity rows."""

import json
from datetime import datetime

import pytest
from fakes.chamber_cli_kit import ChamberCli

from signal_console.server.tool_pages import (
    ActivityLog,
    ProviderContext,
    ToolActivity,
    ToolReadError,
)
from signal_console.server.tool_pages.hardware import sleepmode
from signal_console.setup_cli import SetupRunner

PROVIDER = sleepmode.PROVIDER
AWAKE = {
    "asleep": False,
    "since": None,
    "wake_at": None,
    "woke_at": None,
    "woke_by": None,
    "keeper_running": False,
    "monitors": [],
    "lighting": [],
    "notes": [],
}
MONITORS = [
    {
        "device_name": f"\\\\.\\DISPLAY{n}",
        "friendly_name": "",
        "method": "ddc-off",
        "detail": "",
        "is_projector": n == 3,
    }
    for n in (1, 2, 3)
]
ASLEEP = {
    **AWAKE,
    "asleep": True,
    "since": "2026-12-15T22:40:00",
    "wake_at": "2026-12-16T07:00:00",
    "keeper_running": True,
    "monitors": MONITORS,
    "lighting": ["OpenRGB turned off 3 of 4 devices"],
}
RESTORE = "OpenRGB loaded the `day` profile"


@pytest.fixture
def ctx(tmp_path, console) -> ProviderContext:
    return ProviderContext(
        repo_root=tmp_path,
        setup=SetupRunner(["unused"], tmp_path),
        daemon=console.services.daemon,
        activity=ToolActivity(ActivityLog(tmp_path / "activity"), "sleepmode"),
        now=lambda: datetime(2026, 12, 15, 12, 0).astimezone(),
    )


@pytest.fixture
def cli(monkeypatch, tmp_path):
    PROVIDER._last = None  # each test starts from a first read
    folder = tmp_path / "cli"
    folder.mkdir()
    return ChamberCli(monkeypatch, folder, sleepmode)


def _written(tmp_path) -> list[tuple[str, str]]:
    path = tmp_path / "activity" / "sleepmode.jsonl"
    rows = (
        [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        if path.exists()
        else []
    )
    return [(row["kind"], row["text"]) for row in rows]


def _config(tmp_path, text):
    folder = tmp_path / "tools" / "sleepmode"
    folder.mkdir(parents=True)
    (folder / "sleepmode.toml").write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("toml", "local_exe", "expected"),
    [
        (None, True, {"enabled": True, "openrgb_found": True, "config_error": None}),
        ("[lighting]\nenabled = false\n", False, {"enabled": False, "openrgb_found": False}),
        (
            '[lighting]\nopenrgb_path = "C:/nowhere/OpenRGB.exe"\n',
            True,
            {"openrgb_path": "C:/nowhere/OpenRGB.exe", "openrgb_found": False},
        ),
        ("[lighting\n", True, {"enabled": True, "openrgb_found": True}),  # malformed: defaults
        (
            "no-localappdata",
            False,
            {
                "openrgb_path": "%LOCALAPPDATA%\\Programs\\OpenRGB\\OpenRGB.exe",
                "openrgb_found": False,
            },
        ),
    ],
)
async def test_view_merges_status_and_the_lights(
    cli, ctx, tmp_path, monkeypatch, toml, local_exe, expected
):
    app_data = tmp_path / "local"
    if local_exe:
        exe = app_data / "Programs" / "OpenRGB" / "OpenRGB.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("")
    monkeypatch.setenv("LOCALAPPDATA", str(app_data))
    if toml == "no-localappdata":
        monkeypatch.delenv("LOCALAPPDATA")
    elif toml:
        _config(tmp_path, toml)
    cli.canned("status", ASLEEP)

    view = await PROVIDER.view(ctx)

    assert {k: v for k, v in view.items() if k != "lights"} == ASLEEP
    assert expected.items() <= view["lights"].items()
    if toml == "[lighting\n":
        assert view["lights"]["config_error"].startswith("sleepmode.toml couldn't be read")
    assert cli.calls("status") == [["status", "--json"]]


async def test_a_failing_status_is_the_read_error(cli, ctx):
    cli.canned("status", exit_code=1, stderr="sleepmode: state.json is malformed: bad")

    with pytest.raises(ToolReadError) as caught:
        await PROVIDER.view(ctx)

    assert caught.value.words == "the state couldn't be read: state.json is malformed: bad"
    assert caught.value.fix == sleepmode.STATUS_FIX
    assert caught.value.command is None


async def test_rows_for_a_sleep_a_note_and_a_wake(cli, ctx, tmp_path):
    woke = {
        **AWAKE,
        "woke_by": "schedule",
        "lighting": [*ASLEEP["lighting"], RESTORE],
        "notes": ["OpenRGB couldn't turn off desk lamp"],
    }
    for status in (AWAKE, ASLEEP, {**ASLEEP, "notes": woke["notes"]}, woke):
        cli.canned("status", status)
        await PROVIDER.view(ctx)

    assert _written(tmp_path) == [
        ("slept", "until 07:00 · 2 screens dark, OpenRGB turned off 3 of 4 devices"),
        ("note", "OpenRGB couldn't turn off desk lamp"),
        ("woke", f"by schedule · screens back, {RESTORE}"),
    ]
