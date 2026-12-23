"""The composer's commands: GET /api/agent/commands and POST /api/agent/command (door: local).

The list is the agent's own commands plus the skills catalog; a run goes through
`agents.commands.run_command`. A refused command is a 400 `{error}` with its reason;
a daemon that can't be reached is a 502 `{error}` without internal details.
"""

from pathlib import Path

from aiohttp import web

from signal_console.agents import DaemonError, RequestError
from signal_console.agents.commands import CommandRefused, command_list, run_command
from signal_console.paths import REPO_ROOT
from signal_console.server.routes.agents.ids import checked_agent_id
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY
from signal_console.skills.catalog import SkillSource, default_sources


def _sources() -> list[SkillSource]:
    """The skill folders the catalog reads (looked up per request: skills can be added any time)."""
    return default_sources(REPO_ROOT, Path.home())


async def list_commands(request: web.Request) -> web.Response:
    """`?agent=` -> `{commands: [row, ...]}`: the agent's commands, then the skills."""
    agent = checked_agent_id(request.query.get("agent"))
    try:
        rows = await command_list(request.app[SERVICES_KEY].daemon, agent, _sources())
    except DaemonError as error:
        raise bad_gateway(error) from error
    return web.json_response({"commands": rows})


async def run(request: web.Request) -> web.Response:
    """`{agent, name, args?, source?}` -> 200 `{text}` (a readout) or 202 `{id}` (framed)."""
    body = await read_json_object(request)
    agent = checked_agent_id(body.get("agent"))
    name, args, source = body.get("name"), body.get("args", ""), body.get("source")
    if not isinstance(name, str) or not name.strip():
        raise bad_request("name must be a command name")
    if not isinstance(args, str) or not (source is None or isinstance(source, str)):
        raise bad_request("args and source must be text")
    services = request.app[SERVICES_KEY]
    try:
        result = await run_command(services.daemon, agent, name, args, source, _sources())
    except (CommandRefused, RequestError) as error:
        raise bad_request(str(error)) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    if result.request is not None:
        return web.json_response({"id": services.dispatcher.submit(result.request)}, status=202)
    return web.json_response({"text": result.text})


ROUTES = (
    RouteSpec("GET", "/api/agent/commands", list_commands, LOCAL),
    RouteSpec("POST", "/api/agent/command", run, LOCAL),
)
