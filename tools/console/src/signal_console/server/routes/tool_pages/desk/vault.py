"""The Vault page's login routes (door: local only, never the phone).

`POST /api/tools/vault/add {name, id, origins, confirm}`, `.../edit {id, name, origins, confirm}`,
`.../password {id}` and `.../remove {id}` each run `vault dialog`, which opens the vault's own
window or Allow dialog on this PC. The body never holds a username or password (a secret-looking
key is a 400 before any command runs). 200 `{ok, reason, words, id, name}` for every reply the
vault gave (a refusal is words, not an HTTP error); 400 `{error}` for a bad body; 502 `{error}`
when the vault gave no valid reply. No activity row: the vault's audit line becomes one.
"""

from typing import Any

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import json_error
from signal_console.server.tool_pages.desk import (
    VaultNoAnswer,
    check_id_body,
    check_login_body,
    dialog_argv,
    run_vault_dialog,
)

TOOL = "vault"
NO_ANSWER_WORDS = "the vault didn't answer: nothing was changed"


async def _answer(argv: list[str]) -> web.Response:
    """Run the dialog and reply with the allowlisted fields only (never the CLI's output)."""
    try:
        outcome = await run_vault_dialog(argv)
    except VaultNoAnswer:
        raise json_error(web.HTTPBadGateway, NO_ANSWER_WORDS) from None
    return web.json_response(
        {
            "ok": outcome.ok,
            "reason": outcome.reason,
            "words": outcome.words,
            "id": outcome.credential_id,
            "name": outcome.name,
        }
    )


async def _login_argv(request: web.Request, kind: str) -> list[str]:
    """The argv for an add or edit request; 400 before anything runs when the body is wrong."""
    body: dict[str, Any] = await read_json_object(request)
    try:
        fields = check_login_body(body)
    except ValueError as error:
        raise bad_request(str(error)) from error
    return dialog_argv(kind, fields.credential_id, fields)


async def _id_argv(request: web.Request, kind: str) -> list[str]:
    """The argv for a password or remove request."""
    body: dict[str, Any] = await read_json_object(request)
    try:
        credential_id = check_id_body(body)
    except ValueError as error:
        raise bad_request(str(error)) from error
    return dialog_argv(kind, credential_id)


async def post_add(request: web.Request) -> web.Response:
    """Add a login: the vault's window asks for the username and password."""
    return await _answer(await _login_argv(request, "add"))


async def post_edit(request: web.Request) -> web.Response:
    """Change a login's name, sites or fill policy (Allow, then Hello)."""
    return await _answer(await _login_argv(request, "edit"))


async def post_password(request: web.Request) -> web.Response:
    """Change a login's password: the vault's window asks for it."""
    return await _answer(await _id_argv(request, "password"))


async def post_remove(request: web.Request) -> web.Response:
    """Remove a login (Allow, then Hello)."""
    return await _answer(await _id_argv(request, "remove"))


ROUTES = (
    RouteSpec("POST", f"/api/tools/{TOOL}/add", post_add, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/edit", post_edit, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/password", post_password, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/remove", post_remove, LOCAL),
)
