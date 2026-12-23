"""GET /api/desktop/skills and POST /api/desktop/skill (door: local): a shell's `/` list.

A shell shows the installed skills and runs one as the composer does: framed, through main.
One typed in an agent's composer names that agent, so a private job's is refused unframed.
It names a skill by its folder, so the agent's own commands (`/clear`, `/model`) can't be run.
"""

import asyncio
from pathlib import Path

from aiohttp import web

from signal_console.agents import DaemonError, RequestError
from signal_console.agents.commands import CommandRefused, run_command
from signal_console.paths import REPO_ROOT
from signal_console.server.routes.json_body import bad_gateway, bad_request, read_json_object
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.services import SERVICES_KEY
from signal_console.skills.catalog import SkillSource, default_sources, list_skills

# What a shell needs to show a skill and to name the one that was picked.
SHOWN_FIELDS = ("name", "summary", "source", "path")


def _sources() -> list[SkillSource]:
    """The skill folders (looked up per request: skills can be added any time)."""
    return default_sources(REPO_ROOT, Path.home())


async def get_skills(request: web.Request) -> web.Response:
    """`{skills: [{name, summary, source, path}]}`: the installed skills that can run."""
    rows = await asyncio.to_thread(list_skills, _sources())
    skills = [{field: row[field] for field in SHOWN_FIELDS} for row in rows if row["valid"]]
    return web.json_response({"skills": skills})


async def run_skill(request: web.Request) -> web.Response:
    """`{name, path, args?, agent?}` -> 202 `{id}`: run that folder's skill, starting main if
    it's off. `agent` is whose composer it was typed in (main when left out)."""
    body = await read_json_object(request)
    name, path, args = body.get("name"), body.get("path"), body.get("args", "")
    agent = body.get("agent", "")
    if not all(isinstance(value, str) for value in (name, path, args, agent)):
        raise bad_request("name, path, args and agent must be text")
    services = request.app[SERVICES_KEY]
    try:
        target = agent or (await services.daemon.call("ensure_main"))["id"]
        result = await run_command(services.daemon, target, name, args, path, _sources())
        if agent:  # The framed request goes to main, which may be off.
            await services.daemon.call("ensure_main")
    except (CommandRefused, RequestError) as error:
        raise bad_request(str(error)) from error
    except DaemonError as error:
        raise bad_gateway(error) from error
    return web.json_response({"id": services.dispatcher.submit(result.request)}, status=202)


ROUTES = (
    RouteSpec("GET", "/api/desktop/skills", get_skills, LOCAL),
    RouteSpec("POST", "/api/desktop/skill", run_skill, LOCAL),
)
