"""GET /api/skills: the installed skills with their source in text (door: local).

Each row also carries `installedWith`: the tool that installs it, for a tool skill (setup copies
it into the user's skills folder), else "".
"""

import asyncio
import logging
from pathlib import Path
from typing import Any

from aiohttp import web

from signal_console.paths import REPO_ROOT
from signal_console.server.routes.registry import LOCAL, RouteSpec
from signal_console.server.tool_pages.frame.registry import load_registry, skill_owners
from signal_console.skills.catalog import USER_SOURCE, default_sources, list_skills

logger = logging.getLogger(__name__)


def _mark_tool_skills(rows: list[dict[str, Any]], home: Path) -> None:
    """Give each row `installedWith`: the installing tool's name for a tool skill in the user's
    folder (setup copies it there), else "". An unreadable registry leaves every row "" (logged)."""
    try:
        owners = skill_owners(load_registry())
    except (OSError, ValueError, KeyError) as error:
        logger.warning("Couldn't read the tool registry for tool skills: %s", error)
        owners = {}
    user_folder = home / ".claude" / "skills"
    for row in rows:
        folder = Path(row["path"])
        is_users = row["source"] == USER_SOURCE and folder.parent == user_folder
        row["installedWith"] = owners.get(folder.name, "") if is_users else ""


def _read_rows(home: Path) -> list[dict[str, Any]]:
    """The catalog rows, marked with the tool that installed each tool skill (reads files)."""
    # TODO: pass the adapter's command names once the daemon `commands` op (d01) is wired in.
    rows = list_skills(default_sources(REPO_ROOT, home))
    _mark_tool_skills(rows, home)
    return rows


async def get_skills(request: web.Request) -> web.Response:
    """`{skills: [row, ...]}`; see skills/catalog for the row fields."""
    return web.json_response({"skills": await asyncio.to_thread(_read_rows, Path.home())})


ROUTES = (RouteSpec("GET", "/api/skills", get_skills, LOCAL),)
