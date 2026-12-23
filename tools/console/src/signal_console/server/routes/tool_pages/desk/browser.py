"""The Browser page's rules routes (door: local).

- `GET  /api/tools/browser/rules?profile=desktop`: `browser-rules show`'s JSON. 400 for a bad
  profile, 502 `{error}` when the command fails.
- `POST /api/tools/browser/rules {profile, rules, base_hash}`: `browser-rules apply`'s JSON plus
  `timed_out` (a denial that came after the dialog's full 120 s wait). The command shows the
  Allow/Deny dialog on this PC when a change lets the browser do more; only Allow writes.
  400 for a body that fails the shape check (before any command runs), 409 while a dialog is
  already up, 502 when the command fails. A save writes an activity row, and the provider's
  held `show` is dropped so the next poll reads the new rules.
- `POST /api/tools/browser/rules/test-pattern {pattern, text}`: `{ok, matches}` or `{ok: false,
  words}`; the match runs in a child the command starts, never in the console.
"""

import asyncio

from aiohttp import web

from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.tool_pages.common import context_for, json_error
from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk.browser import PROVIDER, rules

TOOL = "browser"
PROFILE_WORDS = {
    "desktop": "desktop browser",
    "jobs": "job runner's browser",
    "docker": "container browser",
}
DIALOG_UP_WORDS = "the desktop dialog is already up; answer it first"
# One desktop dialog at a time: a second apply would stack a dialog on the first.
_DIALOG_LOCK = asyncio.Lock()


def _bad_gateway(error: ToolReadError) -> web.HTTPException:
    return json_error(web.HTTPBadGateway, error.words)


async def get_rules(request: web.Request) -> web.Response:
    """The profile's `show` JSON."""
    try:
        profile = rules.check_profile(request.query.get("profile", "desktop"))
    except ValueError as error:
        raise bad_request(str(error)) from error
    try:
        return web.json_response(await rules.show_rules(profile))
    except ToolReadError as error:
        raise _bad_gateway(error) from error


def _row_words(profile: str, reply: dict) -> str | None:
    """The activity row for an apply reply, or None when nothing was saved or refused."""
    who = PROFILE_WORDS[profile]
    if not reply.get("ok"):
        return f"{who} rules not changed: {reply.get('words', 'refused')}"
    if not reply.get("changed"):
        return None
    how = "allowed on the desktop" if reply.get("asked") else "stricter, no dialog"
    return f"{who} rules saved ({how})"


async def post_rules(request: web.Request) -> web.Response:
    """Apply `{profile, rules, base_hash}` through the command; answers its reply."""
    body = await read_json_object(request)
    try:
        profile = rules.check_profile(body.get("profile"))
        proposed = rules.check_rules(body.get("rules"))
        base_hash = rules.check_hash(body.get("base_hash"))
    except ValueError as error:
        raise bad_request(str(error)) from error
    if _DIALOG_LOCK.locked():
        raise json_error(web.HTTPConflict, DIALOG_UP_WORDS)
    async with _DIALOG_LOCK:
        try:
            reply, waited_s = await rules.apply_rules(profile, proposed, base_hash)
        except ToolReadError as error:
            raise _bad_gateway(error) from error
        finally:
            PROVIDER.invalidate_rules()  # even a failed run may have written before it died
    reply["timed_out"] = reply.get("reason") == "denied" and waited_s >= rules.DIALOG_ANSWER_S
    words = _row_words(profile, reply)
    if words:
        context_for(request, TOOL).activity.record("rules", words)
    return web.json_response(reply)


async def post_test_pattern(request: web.Request) -> web.Response:
    """Try `{pattern, text}` in the command's child process."""
    body = await read_json_object(request)
    try:
        pattern, text = rules.check_try(body)
    except ValueError as error:
        raise bad_request(str(error)) from error
    try:
        return web.json_response(await rules.try_pattern(pattern, text))
    except ToolReadError as error:
        raise _bad_gateway(error) from error


ROUTES = (
    RouteSpec("GET", f"/api/tools/{TOOL}/rules", get_rules, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/rules", post_rules, LOCAL),
    RouteSpec("POST", f"/api/tools/{TOOL}/rules/test-pattern", post_test_pattern, LOCAL),
)
