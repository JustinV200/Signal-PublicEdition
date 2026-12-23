"""The Vault page's login routes: bodies checked first, the vault's reply worded, no raw output."""

import json

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.tool_pages.desk.vault import dialogs as vault_dialogs
from signal_console.server.tool_pages.desk.vault.requests import NEVER_SENT_WORDS

ADD = {
    "name": "Canvas",
    "id": "canvas",
    "origins": ["https://canvas.test", "https://b.test"],
    "confirm": "always",
}
EDIT = {"id": "github", "name": "GitHub", "origins": ["https://github.com"], "confirm": "never"}
ID_ONLY = {"id": "github"}
ROUTES = [
    ("add", ADD),
    ("edit", EDIT),
    ("password", ID_ONLY),
    ("remove", ID_ONLY),
]


def _reply(reason, credential_id="canvas", name="Canvas"):
    ok = reason in ("added", "password_changed", "edited", "removed")
    return json.dumps({"id": credential_id, "name": name, "ok": ok, "reason": reason})


@pytest.mark.parametrize(("kind", "body"), ROUTES)
async def test_vault_routes_never_run_with_a_secret_field(pages, monkeypatch, kind, body):
    cli = FakeCli(monkeypatch, vault_dialogs)

    response = await pages.post(f"/api/tools/vault/{kind}", {**body, "password": "hunter2"})

    assert response.status == 400
    assert (await response.json())["error"] == NEVER_SENT_WORDS
    assert cli.calls == []


@pytest.mark.parametrize(
    ("kind", "body", "tail", "words"),
    [
        (
            "add",
            ADD,
            ["add", "canvas", "--name=Canvas", "--origin=https://canvas.test"]
            + ["--origin=https://b.test", "--confirm=always", "--via=page"],
            "Added Canvas",
        ),
        (
            "edit",
            EDIT,
            ["edit", "github", "--name=GitHub", "--origin=https://github.com"]
            + ["--confirm=never", "--via=page"],
            "Saved GitHub",
        ),
        (
            "password",
            ID_ONLY,
            ["password", "github", "--via=page"],
            "Changed the password for GitHub",
        ),
        ("remove", ID_ONLY, ["remove", "github", "--via=page"], "Removed GitHub"),
    ],
)
async def test_each_route_runs_its_dialog_command(pages, monkeypatch, kind, body, tail, words):
    cli = FakeCli(monkeypatch, vault_dialogs)
    done = {"add": "added", "edit": "edited", "password": "password_changed", "remove": "removed"}
    name = "Canvas" if kind == "add" else "GitHub"
    cli.answer(tuple(tail), _reply(done[kind], body["id"], name))

    response = await pages.post(f"/api/tools/vault/{kind}", body)

    assert response.status == 200
    assert await response.json() == {
        "ok": True,
        "reason": done[kind],
        "words": words,
        "id": body["id"],
        "name": name,
    }
    assert cli.calls[0][-len(tail) - 1 :] == ["dialog", *tail]
    assert cli.options[0] == {"ends_group": True}  # a timeout takes the dialog's window too
    assert pages.activity("vault") == []  # the vault's audit line becomes the row, not the route


@pytest.mark.parametrize(
    ("stdout", "code", "status", "words"),
    [
        (_reply("cancelled"), 1, 200, "Nothing saved: the vault window was cancelled"),
        (
            _reply("busy"),
            1,
            200,
            "A vault window is already open on this PC: finish or cancel it first",
        ),
        (_reply("error", "", ""), 1, 200, "The vault hit an error: nothing was changed"),
        ("hunter2", 1, 502, None),
        (_reply(["added"]), 1, 502, None),  # non-string reason
        (_reply("added"), 1, 502, None),  # ok disagrees with the exit code
    ],
)
async def test_dialog_outcomes_are_worded_and_never_echo_output(
    pages, monkeypatch, stdout, code, status, words
):
    cli = FakeCli(monkeypatch, vault_dialogs)
    cli.answer(("--via=page",), stdout, code, stderr="hunter2")

    response = await pages.post("/api/tools/vault/add", ADD)

    text = await response.text()
    assert response.status == status and "hunter2" not in text
    if words:
        body = json.loads(text)
        assert body["words"] == words and body["ok"] is False


async def test_a_timeout_is_a_bad_gateway(pages, monkeypatch):
    cli = FakeCli(monkeypatch, vault_dialogs)
    cli.fail(("--via=page",), "vault dialog didn't answer in 480 s")

    response = await pages.post("/api/tools/vault/remove", ID_ONLY)

    assert response.status == 502
    assert (await response.json())["error"] == "the vault didn't answer: nothing was changed"
