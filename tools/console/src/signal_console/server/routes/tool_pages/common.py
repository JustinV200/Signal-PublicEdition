"""What the tool page routes share: the tool in the path, the activity folder, the context.

Not a route module (`ROUTES = ()`). A tool with no provider has no page: 404.
"""

import json
from datetime import datetime
from typing import Any

from aiohttp import web

from signal_console.paths import REPO_ROOT
from signal_console.server.services import SERVICES_KEY
from signal_console.server.tool_pages import (
    ACTIVITY_DIR,
    ActivityLog,
    Provider,
    ProviderContext,
    ToolActivity,
    providers,
)

# The tool in a path. No regex here: the pinned route tables compare registered paths with
# aiohttp's canonical ones, which drop it. Only a tool with a provider passes `tool_of`.
TOOL_PART = "{tool}"

ROUTES = ()


def json_error(status_class: type[web.HTTPException], text: str, **extra: Any) -> web.HTTPException:
    """A JSON `{error, ...}` response to raise."""
    return status_class(text=json.dumps({"error": text, **extra}), content_type="application/json")


def tool_of(request: web.Request) -> tuple[str, Provider]:
    """The tool in the path and its provider.

    Raises:
        web.HTTPNotFound: The tool has no page.
    """
    tool = request.match_info["tool"]
    provider = providers().get(tool)
    if provider is None:
        raise json_error(web.HTTPNotFound, f"{tool} has no page")
    return tool, provider


def activity_log(request: web.Request) -> ActivityLog:
    """The activity files, in .state/activity beside the appearance file."""
    return ActivityLog(request.app[SERVICES_KEY].appearance_path.parent / ACTIVITY_DIR)


def context_for(request: web.Request, tool: str) -> ProviderContext:
    """What `tool`'s provider may use for this request."""
    services = request.app[SERVICES_KEY]
    return ProviderContext(
        repo_root=REPO_ROOT,
        setup=services.setup,
        daemon=services.daemon,
        activity=ToolActivity(activity_log(request), tool),
        now=lambda: datetime.now().astimezone(),
        rooms=services.rooms,
    )
