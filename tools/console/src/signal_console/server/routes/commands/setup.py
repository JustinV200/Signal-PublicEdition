"""The setup wizard's routes: POST /api/setup/run and POST /api/setup/terminal.

Like the buttons, these act directly on the owner's click in the logged-in page (the
guard has checked Host, Origin and X-Console-Token), never on a message. /run runs one
fixed setup CLI command (signal_console.setup_cli builds its argv) and streams its
output as NDJSON: `{"line": "..."}` per output line, then `{"exit": <code>}`. Status, list and
the task list come from the console's snapshot cache (no process); a command that writes drops
what it changed from the cache afterwards.
"""

import json

from aiohttp import web

from signal_console.paths import REPO_ROOT
from signal_console.server.routes.commands.ndjson import close_ndjson, open_ndjson
from signal_console.server.routes.commands.setup_cached import cached_lines, tools_of
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY
from signal_console.setup_cli import SetupBusy, SetupRequestError, build_call, open_terminal
from signal_console.setup_snapshot import status_cache_for


async def run_setup(request: web.Request) -> web.StreamResponse:
    """`{command, ...}` -> 200 NDJSON stream of the CLI's lines and its exit code.

    400 for an unknown command or a bad field, 409 while another command that writes
    runs (read-only commands, such as list or status, run beside anything). A command
    that loses the race after that check streams its reason with `"busy": true`, then
    exit 1, which the page treats like the 409.
    The exit code follows the setup CLI: 0 done, 1 failed, 2 bad id, 3 needs the user.
    """
    runner = request.app[SERVICES_KEY].setup
    try:
        body = await read_json_object(request)
        call = build_call(body)
        if call.exclusive:
            runner.check_free()
    except SetupRequestError as error:
        raise bad_request(str(error)) from error
    except SetupBusy as error:
        raise web.HTTPConflict(
            text=json.dumps({"error": str(error)}), content_type="application/json"
        ) from error
    response, send = await open_ndjson(request)
    answer = await cached_lines(runner, body)
    try:
        if answer is not None:
            for line in answer[0]:
                await send({"line": line})
            code = answer[1]
        else:
            code = await runner.run(call, lambda line: send({"line": line}))
            if call.exclusive:  # any exit code: a failed write may still have changed things
                status_cache_for(runner).invalidate(tools_of(body))
    except SetupBusy as error:  # lost a race with another click since check_free
        # Marked busy, so the page words it like a 409: nothing failed, nothing to hand off.
        await send({"line": str(error), "busy": True})
        code = 1
    await close_ndjson(response, send, code)
    return response


async def open_setup_terminal(request: web.Request) -> web.Response:
    """`{tool, step}` -> 200 `{ok}` after opening a terminal on `setup.ps1 step <tool> <step>`.

    400 for a bad id or when the terminal can't open.
    """
    body = await read_json_object(request)
    try:
        open_terminal(REPO_ROOT, body.get("tool"), body.get("step"))
    except (SetupRequestError, OSError) as error:
        raise bad_request(str(error)) from error
    return web.json_response({"ok": True})


ROUTES = (
    RouteSpec("POST", "/api/setup/run", run_setup, LOCAL),
    RouteSpec("POST", "/api/setup/terminal", open_setup_terminal, LOCAL),
)
