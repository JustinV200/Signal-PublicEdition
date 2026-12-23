"""GET/POST /api/ui/prefs: defaults, a saved choice, and refusals that change nothing."""

import json

import pytest

PATH = "/api/ui/prefs"
DEFAULTS = {"usageWindows": ["fiveHour", "sevenDay"]}


async def test_prefs_default_then_saved_and_stale_ui_ignored(console):
    headers = console.page_headers()
    assert await (await console.client.get(PATH, headers=headers)).json() == DEFAULTS

    # A stale page still posts the retired `ui` key: not refused, and never stored.
    stale = await console.client.post(PATH, json={"ui": "new"}, headers=headers)
    assert stale.status == 200
    saved = await console.client.post(
        PATH, json={"usageWindows": ["sevenDay", "fiveHour", "sevenDay"]}, headers=headers
    )

    # Windows come back deduped in their fixed order.
    assert await saved.json() == DEFAULTS
    await console.client.post(PATH, json={"usageWindows": []}, headers=headers)
    assert await (await console.client.get(PATH, headers=headers)).json() == {"usageWindows": []}


async def test_old_file_with_ui_key_still_loads_its_windows(console):
    (console.state_dir / "ui.json").write_text(
        json.dumps({"ui": "new", "usageWindows": ["sevenDay"]})
    )
    response = await console.client.get(PATH, headers=console.page_headers())
    assert await response.json() == {"usageWindows": ["sevenDay"]}


async def test_bad_file_reads_as_defaults(console):
    (console.state_dir / "ui.json").write_text('{"usageWindows": "x"}')
    response = await console.client.get(PATH, headers=console.page_headers())
    assert await response.json() == DEFAULTS


@pytest.mark.parametrize(
    "body",
    [
        {"usageWindows": "fiveHour"},
        {"usageWindows": ["monthly"]},
        {"ui": "new", "usageWindows": [5]},
    ],
)
async def test_prefs_refuse_unknown_window(console, body):
    headers = console.page_headers()
    response = await console.client.post(PATH, json=body, headers=headers)
    assert response.status == 400
    assert await (await console.client.get(PATH, headers=headers)).json() == DEFAULTS
