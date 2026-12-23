"""The Settings > Models routes, against the fake daemon and tmp copies of both files."""

import json

import pytest

SOURCES = [
    {"source": "claude", "is_on": True, "is_installed": True, "is_signed_in": True, "models": []},
    {
        "source": "local",
        "is_on": True,
        "is_installed": True,
        "is_signed_in": None,
        "models": [{"ref": "opus", "ranked_as": "claude-opus-5-6"}],
    },
]
CHOICES = "/api/models/choices"


def _sources(**local) -> dict:
    return {"sources": [SOURCES[0], SOURCES[1] | local]}


async def _post(console, path: str, body: dict):
    response = await console.client.post(path, json=body, headers=console.page_headers())
    return response.status, await response.json()


async def _catalog(console, query: str = ""):
    response = await console.client.get(
        "/api/models/catalog" + query, headers=console.page_headers()
    )
    return response.status, await response.json()


async def test_catalog_adds_the_reason(console) -> None:
    await console.daemon.start()
    console.daemon.results["list_models"] = _sources()

    status, body = await _catalog(console, "?fresh=1")

    assert status == 200
    assert body["sources"][1]["models"][0]["reason"].startswith("Released")
    assert console.daemon.requests == [("list_models", {"fresh": True})]


async def test_check_local_passes_the_address_on_and_saves_nothing(console) -> None:
    await console.daemon.start()
    check = {"state": "silent", "words": "Nothing answers.", "server": None, "count": 0}
    console.daemon.results["list_models"] = {"check": check}
    url = "http://127.0.0.1:8080"

    assert await _post(console, "/api/models/check-local", {"url": url}) == (200, check)
    assert (await _post(console, "/api/models/check-local", {"url": 5}))[0] == 400
    assert console.daemon.requests == [("list_models", {"check_url": url})]
    assert not console.services.models.choices.exists()


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        (CHOICES, {"field": "style", "value": "saver"}, 200),
        (CHOICES, {"field": "style", "value": "x"}, 400),
        (CHOICES, {"field": "source.codex", "value": True}, 200),
        (
            "/api/models/ranking",
            {"model": "example-27b", "tier": 5, "reason": "tried", "was": None},
            200,
        ),
        ("/api/models/ranking", {"model": "a|b", "tier": 5, "reason": "r", "was": None}, 400),
        ("/api/models/ranking", {"model": "claude-opus-5-6", "confirm": True, "was": None}, 409),
    ],
)
async def test_good_and_bad_bodies(console, path: str, body: dict, status: int) -> None:
    assert (await _post(console, path, body))[0] == status


@pytest.mark.parametrize(
    ("local", "status"),
    [
        ({}, 200),
        ({"is_installed": False}, 409),
        ({"is_on": False}, 409),
    ],
)
async def test_source_off_needs_another_that_can_run(console, local: dict, status: int) -> None:
    await console.daemon.start()
    console.daemon.results["list_models"] = _sources(**local)
    await _post(console, CHOICES, {"field": "source.local", "value": True})

    assert (await _post(console, CHOICES, {"field": "source.claude", "value": False}))[0] == status


async def test_with_the_daemon_down_only_turning_off_is_refused(console) -> None:
    for field, value in [("style", "best"), ("source.local", True), ("usage_cap", "none")]:
        status, settings = await _post(console, CHOICES, {"field": field, "value": value})
        assert status == 200
    assert (settings["style"], settings["sources"]["local"]) == ("best", True)

    status, body = await _post(console, CHOICES, {"field": "source.local", "value": False})
    assert (status, body["error"][:38]) == (409, "The sessions daemon isn't answering, s")
    assert (await _catalog(console))[1] == {"error": "the sessions daemon isn't answering"}
    assert console.daemon.spawns == 0


async def test_approving_a_pin_writes_the_daemons_entry(console) -> None:
    await console.daemon.start()
    entry = {"uploader": "u", "digest": "d1", "files": []}
    console.daemon.results["pin_check"] = {"entry": entry}
    path, model = "/api/models/pin", "local/a-heretic"
    approve = {"model": model, "action": "approve", "sha256": "d1"}

    assert (await _post(console, path, approve | {"sha256": "other"}))[0] == 409
    assert (await _post(console, path, {"model": "opus", "action": "start"}))[0] == 400
    assert (await _post(console, path, approve)) == (200, {"ok": True})
    written = json.loads(console.services.models.choices.read_text(encoding="utf-8"))
    assert written["abliterated"]["pins"] == {model: entry}
    assert console.daemon.requests[-1] == ("pin_check", {"model": model, "action": "result"})
