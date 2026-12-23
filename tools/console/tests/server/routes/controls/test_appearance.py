"""GET/POST /api/settings/appearance: defaults, a saved look, and refusals that change nothing."""

import pytest

PATH = "/api/settings/appearance"
DEFAULTS = {"theme": "quiet-desk", "highContrast": False}


async def test_appearance_defaults_then_saved(console):
    headers = console.page_headers()
    assert await (await console.client.get(PATH, headers=headers)).json() == DEFAULTS

    saved = await console.client.post(PATH, json={"theme": "paper"}, headers=headers)
    await console.client.post(PATH, json={"highContrast": True}, headers=headers)

    assert await saved.json() == {"theme": "paper", "highContrast": False}
    # A key left out keeps its saved value.
    expected = {"theme": "paper", "highContrast": True}
    assert await (await console.client.get(PATH, headers=headers)).json() == expected


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "phosphor"},
        {"theme": ["paper"]},
        {"highContrast": "true"},
        {"theme": "paper", "highContrast": 1},
    ],
)
async def test_appearance_refuses_unknown_theme_or_non_boolean(console, body):
    headers = console.page_headers()
    response = await console.client.post(PATH, json=body, headers=headers)
    assert response.status == 400
    assert await (await console.client.get(PATH, headers=headers)).json() == DEFAULTS
