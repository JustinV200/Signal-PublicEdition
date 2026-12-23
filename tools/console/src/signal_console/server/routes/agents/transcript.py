"""A subagent's transcript: GET /api/agents/{agent}/subagents/{sub}/transcript (door: local).

Read only. `?after=N` pages forward from a byte offset, `?before=N` pages back (not both; the
page opens on the newest part when neither is given). The daemon's page is passed on as is,
including `{found: false}`. Local door only: a transcript holds file contents and local paths
that the phone's path scrub can't reliably clean. Its text is untrusted: pages show it as
plain text. A daemon that can't be reached, or an unknown agent, is a 502 `{error}`.
"""

from aiohttp import web

from signal_console.agents import DaemonError
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.json_body import bad_gateway, bad_request
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY

OFFSET_KEYS = ("after", "before")
MAX_OFFSET_DIGITS = 15  # Beyond any real log size; also keeps int() from failing on huge numbers.


def _offsets(request: web.Request) -> dict[str, int]:
    """The offsets in the query (non-negative ints, at most one), or a 400."""
    given = {key: request.query[key] for key in OFFSET_KEYS if key in request.query}
    if len(given) > 1:
        raise bad_request("give after or before, not both")
    offsets: dict[str, int] = {}
    for key, text in given.items():
        if not text.isascii() or not text.isdecimal() or len(text) > MAX_OFFSET_DIGITS:
            raise bad_request(f"{key} must be a whole number of bytes, 0 or more")
        offsets[key] = int(text)
    return offsets


async def transcript(request: web.Request) -> web.Response:
    """One page of the subagent's log, as the daemon read it."""
    args = {
        "id": checked_agent_id(request.match_info["agent"]),
        "sub": checked_agent_id(request.match_info["sub"], "sub"),
        **_offsets(request),
    }
    try:
        page = await request.app[SERVICES_KEY].daemon.call("subagent_transcript", args)
        if not isinstance(page, dict):
            raise DaemonError("the sessions daemon sent no transcript")
    except DaemonError as error:
        raise bad_gateway(error) from error
    return web.json_response(page)


ROUTES = (RouteSpec("GET", "/api/agents/{agent}/subagents/{sub}/transcript", transcript, LOCAL),)
