"""The named managers' routes: which key opens which, and what a daemon refusal becomes."""

import json

from signal_jsonstate import StateFileError

from signal_console.paths import DESKTOP_KEY_HEADER, NAMED_MANAGERS_FILE
from signal_console.server.routes import named_managers

FIELDS = {"name": "Desk", "model": None, "repo": None, "instructions": "Be brief."}
OPENED = {
    "agent": "s-1",
    "name": "Desk",
    "state": "stopped",
    "model_label": "C:\\models\\big.gguf, local",
    "is_local": True,
}


def _desktop(console) -> dict[str, str]:
    console.services.desktop_key.enable()
    return {DESKTOP_KEY_HEADER: console.services.desktop_key.path.read_text()}


async def _post(console, path, body, headers=None):
    return await console.client.post(path, json=body, headers=headers or console.page_headers())


async def test_the_page_edits_the_list_and_restores_a_damaged_file(console):
    reply = await _post(console, "/api/named-managers", FIELDS)
    manager = (await reply.json())["manager"]
    again = await _post(console, "/api/named-managers", FIELDS)
    assert (again.status, (await again.json())["code"]) == (409, "refused")
    assert (await _post(console, "/api/named-managers", FIELDS | {"x": 1})).status == 400
    bad_delete = {"id": manager["id"], "x": 1}
    assert (await _post(console, "/api/named-managers/delete", bad_delete)).status == 400

    (console.state_dir / NAMED_MANAGERS_FILE).write_text("{", encoding="utf-8")
    listed = await console.client.get("/api/named-managers", headers=console.page_headers())
    assert await listed.json() == {"managers": [], "isUnreadable": True, "hasLastGood": True}
    reply = await _post(console, "/api/named-managers/restore", {})
    assert await reply.json() == {"restored": True}
    listed = await console.client.get("/api/named-managers", headers=console.page_headers())
    assert (await listed.json())["managers"] == [manager]
    reply = await _post(console, "/api/named-managers/delete", {"id": manager["id"]})
    assert reply.status == 200


async def test_a_file_in_use_is_told_without_the_words_the_page_puts_in_front(console, monkeypatch):
    def in_use(error):
        def refuse(*args, **kwargs):
            raise error

        return refuse

    words = {"error": "The file is in use. Try again.", "code": "refused"}
    monkeypatch.setattr(named_managers, "read_managers", in_use(PermissionError("x")))
    listed = await console.client.get("/api/named-managers", headers=console.page_headers())
    assert (listed.status, await listed.json()) == (409, words)
    monkeypatch.setattr(named_managers, "save_manager", in_use(StateFileError("x")))
    saved = await _post(console, "/api/named-managers", FIELDS)
    assert (saved.status, await saved.json()) == (409, words)


async def test_each_door_takes_only_its_own_key(console):
    desktop = _desktop(console)
    for path in ("/api/named-managers", "/api/named-managers/open"):
        assert (await _post(console, path, {"name": "Desk"}, desktop)).status in (401, 403)
    for path in ("/api/desktop/manager", "/api/desktop/manager/model"):
        assert (await _post(console, path, {"name": "Desk"})).status == 403
    assert console.daemon.requests == []


async def test_the_desktop_calls_reach_the_daemon_and_answer_in_the_contract(console):
    desktop = _desktop(console)
    await console.daemon.start()
    option = {
        "ref": "local/C:\\models\\big.gguf",
        "label": "C:\\models\\big.gguf",
        "tier": None,
        "how": "new_chat",
        "is_current": False,
        "refused": None,
        "note": "Starts a new chat.",
    }
    group = {
        "source": "local",
        "title": "Local",
        "how": "new_chat",
        "refused": None,
        "options": [option],
    }
    console.daemon.results = {
        "open_named": OPENED,
        "stop_named": {"id": "s-1", "state": "stopped", "error": None},
        "named_models": {"usage": None, "refused": None, "groups": [group]},
        "switch_named": {"state": "switched", "label": "Opus", "is_local": False},
    }
    reply = await _post(console, "/api/desktop/manager", {"name": "Desk"}, desktop)
    assert await reply.json() == {
        "agent": "s-1",
        "name": "Desk",
        "state": "stopped",
        "model": {"label": "big.gguf, local", "isLocal": True},
    }
    reply = await _post(console, "/api/desktop/manager/stop", {"name": "Desk"}, desktop)
    assert await reply.json() == {}
    reply = await console.client.get("/api/desktop/manager/models?name=Desk", headers=desktop)
    shown = (await reply.json())["groups"][0]
    assert (shown["isLocal"], shown["how"]) == (True, "newChat")
    assert shown["options"][0] == {
        "ref": option["ref"],
        "label": "big.gguf",
        "tier": None,
        "how": "newChat",
        "isCurrent": False,
        "refused": None,
        "note": "Starts a new chat.",
    }
    body = {"name": "Desk", "model": "opus", "newChat": True}
    reply = await _post(console, "/api/desktop/manager/model", body, desktop)
    assert await reply.json() == {"state": "switched", "label": "Opus", "isLocal": False}
    assert console.daemon.requests[-1] == (
        "switch_named",
        {"name": "Desk", "model": "opus", "new_chat": True},
    )
    assert not any("sender" in args for _, args in console.daemon.requests)


async def test_refused_bodies_and_daemon_answers(console):
    desktop = _desktop(console)
    for path, body in (
        ("/api/desktop/manager", {"name": "Desk", "sender": "main"}),
        ("/api/desktop/manager/stop", {"name": ""}),
        ("/api/desktop/manager/model", {"name": "Desk", "model": "opus", "newChat": 1}),
    ):
        assert (await _post(console, path, body, desktop)).status == 400
    reply = await console.client.get("/api/desktop/manager/models?name=a&x=1", headers=desktop)
    assert reply.status == 400
    await console.daemon.start()

    async def answer(path="/api/desktop/manager"):
        reply = await _post(console, path, {"name": "Desk"}, desktop)
        return reply.status, json.loads(await reply.text())

    console.daemon.results["open_named"] = {"refused": "not_set_up", "error": "No such one."}
    assert await answer() == (409, {"error": "No such one.", "code": "not-set-up"})
    console.daemon.op_errors["open_named"] = "Its folder is gone."
    assert await answer() == (409, {"error": "Its folder is gone.", "code": "refused"})
    console.daemon.op_errors["open_named"] = "unknown op: 'open_named'"
    status, body = await answer()
    assert status == 502 and "newer sessions daemon" in body["error"]
    console.daemon.op_errors["open_named"] = "internal error in the sessions daemon: boom"
    status, body = await answer()
    assert status == 502 and "boom" not in body["error"]
