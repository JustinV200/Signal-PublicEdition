"""The model menu's routes: what they send the daemon, and what they refuse before it."""

import pytest

AGENT = "s-1a2b3c4d"
SUB = {"agent": AGENT, "subagent": "toolu_1", "model": "haiku", "when": "next"}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/agent/model", {"agent": "bad id", "model": "opus"}),
        ("/api/agent/model", {"agent": AGENT}),
        ("/api/agent/model", {"agent": AGENT, "model": "  "}),
        ("/api/agent/subagent-model", SUB | {"when": "later"}),
        ("/api/agent/subagent-model", SUB | {"subagent": "a b"}),
    ],
)
async def test_a_bad_id_or_missing_model_is_400(console, path, body):
    response = await console.client.post(path, json=body, headers=console.page_headers())
    assert response.status == 400
    assert console.daemon.requests == []


async def test_a_switch_refreshes_the_tree(console):
    console.daemon.results["switch_model"] = {"state": "switched", "label": "Opus"}
    console.services.bridge._refresh_wanted.clear()

    response = await console.client.post(
        "/api/agent/model", json={"agent": AGENT, "model": "opus"}, headers=console.page_headers()
    )

    assert await response.json() == {"state": "switched", "label": "Opus"}
    assert console.daemon.requests == [("switch_model", {"agent": AGENT, "model": "opus"})]
    assert console.services.bridge._refresh_wanted.is_set()


@pytest.mark.parametrize(
    ("error", "said"),
    [
        ("Moving to another source comes later.", "Moving to another source comes later."),
        ("unknown op 'switch_model'; expected one of send", "newer sessions daemon"),
    ],
)
async def test_a_daemon_refusal_is_passed_on(console, error, said):
    console.daemon.op_errors["switch_model"] = error

    response = await console.client.post(
        "/api/agent/model", json={"agent": AGENT, "model": "opus"}, headers=console.page_headers()
    )

    assert response.status == 502
    assert said in (await response.json())["error"]


async def test_the_menus_labels_hold_no_path(console):
    option = {"ref": "local//models/q.gguf", "label": "/models/q.gguf, local"}
    console.daemon.results["switch_options"] = {"groups": [{"options": [option]}]}

    response = await console.client.get(
        f"/api/agent/models?agent={AGENT}", headers=console.page_headers()
    )

    (found,) = (await response.json())["groups"][0]["options"]
    assert (found["label"], found["ref"]) == ("q.gguf, local", "local//models/q.gguf")
