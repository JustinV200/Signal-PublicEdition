"""GET /api/tools/audiohub/devices runs the CLI once per request and answers its part."""

import pytest
from fakes.chamber_cli_kit import ChamberCli

from signal_console.hub import PreviewOutcome
from signal_console.server.routes.tool_pages import hardware as hardware_routes
from signal_console.server.tool_pages.hardware import audiohub

PATH = "/api/tools/audiohub/devices"
REPORT = {"devices": [], "configured": {}, "bluetooth_hint": False}
CRASH = "PortAudioError: Error querying device -1"


@pytest.mark.parametrize(
    ("canned", "expected"),
    [
        ({"answer": REPORT}, {"ok": True, "data": REPORT}),
        (
            {"exit_code": 1, "stderr": CRASH},
            {
                "ok": False,
                "error": f"the device list couldn't be read: audiohub devices exited 1: {CRASH}",
                "fix": audiohub.DEVICES_FIX,
            },
        ),
        (
            {"stderr": "", "exit_code": 0},  # exit 0 with no JSON at all
            {
                "ok": False,
                "error": (
                    "the device list couldn't be read: audiohub devices printed no device list"
                ),
                "fix": audiohub.DEVICES_FIX,
            },
        ),
    ],
)
async def test_devices_route_reads_the_cli_on_request(pages, monkeypatch, canned, expected):
    folder = pages.folder / "audiohub"
    folder.mkdir()
    cli = ChamberCli(monkeypatch, folder, audiohub)
    cli.canned("devices", **canned)

    response = await pages.get(PATH)

    assert response.status == 200
    assert await response.json() == expected
    assert cli.calls("devices") == [["devices", "--json"]]


VOICES_PATH = "/api/tools/audiohub/choices?source=voices"
VOICE_ROWS = [
    {"id": "bm_george", "name": "George", "accent": "British English", "gender": "male"},
    {"id": "ff_siwis", "name": "Siwis", "accent": "French", "gender": ""},
    {"id": "../x", "name": "Bad", "accent": "French", "gender": "male"},
]


@pytest.mark.parametrize(
    ("canned", "expected"),
    [
        (
            {"answer": {"voices": VOICE_ROWS, "voices_file_found": True}},
            {
                "ok": True,
                "data": {
                    "options": [
                        {
                            "value": "bm_george",
                            "label": "George, male (bm_george)",
                            "group": "British English",
                        },
                        {"value": "ff_siwis", "label": "Siwis (ff_siwis)", "group": "French"},
                    ],
                    "missing": audiohub.NOT_INSTALLED,
                    "empty": "",
                },
            },
        ),
        (
            {"answer": {"voices": [], "voices_file_found": False}},
            {
                "ok": True,
                "data": {
                    "options": [],
                    "missing": "not installed",
                    "empty": audiohub.NOT_DOWNLOADED,
                },
            },
        ),
        (
            {"exit_code": 1, "stderr": CRASH},
            {
                "ok": False,
                "error": f"the voice list couldn't be read: audiohub voices exited 1: {CRASH}",
                "fix": audiohub.VOICES_FIX,
            },
        ),
    ],
)
async def test_voices_choices_read_the_cli(pages, monkeypatch, canned, expected):
    folder = pages.folder / "audiohub"
    folder.mkdir()
    cli = ChamberCli(monkeypatch, folder, audiohub)
    cli.canned("voices", **canned)

    response = await pages.get(VOICES_PATH)

    assert response.status == 200
    assert await response.json() == expected
    assert cli.calls("voices") == [["voices", "--json"]]


@pytest.mark.parametrize(("source", "status"), [("nope", 404), ("Bad!", 400)])
async def test_choices_route_refuses_unknown_sources(pages, source, status):
    response = await pages.get(f"/api/tools/audiohub/choices?source={source}")
    assert response.status == status


@pytest.mark.parametrize(
    ("body", "status"),
    [({"voice": "../x"}, 400), ({}, 400), ({"voice": "bf_emma"}, 200)],
)
async def test_preview_route(pages, monkeypatch, body, status):
    asked = []

    def fake_preview(voice):
        asked.append(voice)
        return PreviewOutcome(False, "Voice isn't running.")

    monkeypatch.setattr(hardware_routes, "request_hub_preview", fake_preview)

    response = await pages.post("/api/tools/audiohub/preview", body)

    assert response.status == status
    if status == 200:
        assert await response.json() == {"ok": False, "words": "Voice isn't running."}
        assert asked == ["bf_emma"]
    else:
        assert asked == []
