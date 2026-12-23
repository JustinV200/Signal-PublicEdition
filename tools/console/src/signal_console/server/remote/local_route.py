"""POST /api/local/phone on the local app: what `console phone` asks the running server to do.

Guarded like the other local routes (the local key, server/security), so only
a local process holding .state/local-key reaches it, never a page or the phone.
`{op}` is one of:
- `reload`: re-read remote.json and open or shut the door -> `{on, host}`;
- `pair`, `{label}`: a one-time pairing link -> `{link}`;
- `link`: a one-time browser link to the phone page -> `{link}`;
- `revoke`, `{label}` or `{all: true}`: unpair, sign out every phone page -> `{revoked}`.
A refusal (door shut, bad label, 2 phones paired) is 409 `{error}`; a bad body is 400.
"""

from aiohttp import web

from signal_console.local_api import PHONE_LOCAL_PATH
from signal_console.phone import PhoneError
from signal_console.server.remote.door import PhoneDoor
from signal_console.server.routes import bad_request, read_json_object

DOOR_KEY = web.AppKey("phone_door", PhoneDoor)
NO_DOOR = "this server has no phone door (a test or an older build)"


def add_phone_local_route(app: web.Application, door: PhoneDoor | None) -> None:
    """Register POST /api/local/phone; with no door it answers 409."""
    if door is not None:
        app[DOOR_KEY] = door
    app.router.add_post(PHONE_LOCAL_PATH, phone_local)


async def phone_local(request: web.Request) -> web.Response:
    """Run one `console phone` operation (see the module docstring)."""
    door = request.app.get(DOOR_KEY)
    body = await read_json_object(request)
    if door is None:
        return _conflict(NO_DOOR)
    op = body.get("op")
    try:
        if op == "reload":
            config = await door.reload()
            return web.json_response({"on": config is not None, "host": config and config.host})
        if op == "pair":
            return web.json_response({"link": door.phone.pair_link(_label(body.get("label")))})
        if op == "link":
            return web.json_response({"link": door.phone.preview_link()})
        if op == "revoke":
            label = None if body.get("all") is True else _label(body.get("label"))
            return web.json_response({"revoked": door.phone.revoke(label)})
    except PhoneError as error:
        return _conflict(str(error))
    raise bad_request("op must be reload, pair, link or revoke")


def _label(value: object) -> str:
    if not isinstance(value, str):
        raise bad_request("label must be text")
    return value


def _conflict(reason: str) -> web.Response:
    return web.json_response({"error": reason}, status=409)
