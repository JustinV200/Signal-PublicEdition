"""POST /api/models: an index picks from fixed lists; a bad pick or a refusing file writes nothing.

The fixture's model files live in its tmp folder, never the repo's real settings.
"""

import pytest


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"target": "orchestrator", "field": "model", "index": 99}, 400),
        ({"target": "orchestrator", "field": "model", "index": True}, 400),
        ({"target": "orchestrator", "field": "model", "index": "opus"}, 400),
        ({"target": "voice", "field": "model", "index": 1}, 400),
        ({"target": "settings", "field": "env", "index": 0}, 400),
        # The orchestrator's settings file doesn't exist in the fixture: refused, not created.
        ({"target": "orchestrator", "field": "model", "index": 1}, 409),
    ],
)
async def test_model_pick(console, body, status):
    files = console.services.models

    response = await console.client.post("/api/models", json=body, headers=console.page_headers())

    assert response.status == status
    assert not files.settings.exists()
