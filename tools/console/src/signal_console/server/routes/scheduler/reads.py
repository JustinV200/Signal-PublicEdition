"""The scheduler page's reads (door: local): history, preview, allowed commands, waits and
the mail accounts and the repos.

History and preview run the scheduler's CLI (reads carry no token); a CLI JSON answer
(ok or not) is passed through unchanged. Waits come from the sessions daemon. The mail
accounts (alias and email only, for the mail trigger's select) come from `mail accounts`;
the repos (name and path, for the start-manager select) from `sessions repos`.
"""

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.server.routes.json_body import bad_gateway, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.routes.scheduler.common import (
    PATH,
    cli_json,
    field,
    scheduler_context,
)
from signal_console.server.tool_pages.schedule import (
    MAX_TRIGGER_JSON_CHARS,
    PROVIDER,
    SchedulerCall,
    check_history_id,
    check_history_limit,
    check_json_size,
    fetch_waits,
    read_mail_accounts,
    read_repos,
    run_scheduler,
)

PREVIEW_COUNT = "3"


async def get_history(request: web.Request) -> web.Response:
    """`?item=&limit=` -> the CLI's `{ok, runs}` (oldest first)."""
    item = field(check_history_id, request.query.get("item"))
    limit = field(check_history_limit, request.query.get("limit"))
    call = SchedulerCall(("history", "--item", item, "--limit", str(limit)))
    return web.json_response(await cli_json(run_scheduler(call)))


async def post_preview(request: web.Request) -> web.Response:
    """`{trigger}` -> the CLI's `{ok, describe, next_runs, checked}` or `{ok: false, errors}`."""
    body = await read_json_object(request)
    trigger = field(
        lambda v: check_json_size(v, MAX_TRIGGER_JSON_CHARS, "trigger"), body.get("trigger")
    )
    call = SchedulerCall(("preview", "--count", PREVIEW_COUNT), trigger)
    return web.json_response(await cli_json(run_scheduler(call)))


async def get_commands(request: web.Request) -> web.Response:
    """The Advanced part's data (allowed commands, tool CLIs, uses, caps)."""
    return web.json_response(await PROVIDER.advanced(scheduler_context(request)))


async def get_waits(request: web.Request) -> web.Response:
    """`{waits: [...]}`: the open agent waits, times as local ISO."""
    try:
        waits = await fetch_waits(scheduler_context(request).daemon)
    except DaemonError as error:
        raise bad_gateway(error) from error
    return web.json_response({"waits": waits})


async def _mail_accounts_reply() -> dict:
    """The accounts under their key, the dict shape `cli_json` passes through."""
    return {"accounts": await read_mail_accounts()}


async def get_mail_accounts(request: web.Request) -> web.Response:
    """`{accounts: [{alias, email}]}`, or a 502 with mail's words."""
    return web.json_response(await cli_json(_mail_accounts_reply()))


async def _repos_reply() -> dict:
    """The repos under their key, the dict shape `cli_json` passes through."""
    return {"repos": await read_repos()}


async def get_repos(request: web.Request) -> web.Response:
    """`{repos: [{name, path}]}`, or a 502 with sessions' words."""
    return web.json_response(await cli_json(_repos_reply()))


ROUTES = (
    RouteSpec("GET", f"{PATH}/history", get_history, LOCAL),
    RouteSpec("POST", f"{PATH}/preview", post_preview, LOCAL),
    RouteSpec("GET", f"{PATH}/commands", get_commands, LOCAL),
    RouteSpec("GET", f"{PATH}/waits", get_waits, LOCAL),
    RouteSpec("GET", f"{PATH}/mail-accounts", get_mail_accounts, LOCAL),
    RouteSpec("GET", f"{PATH}/repos", get_repos, LOCAL),
)
