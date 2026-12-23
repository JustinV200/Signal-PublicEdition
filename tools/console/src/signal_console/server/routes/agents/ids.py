"""A checked agent id for the agent routes' bodies and queries (a helper: it serves no route)."""

from typing import Any

from signal_console.server.routes.controls.agents import AGENT_ID_PATTERN
from signal_console.server.routes.json_body import bad_request


def checked_agent_id(value: Any, field: str = "agent") -> str:
    """The value when it is an agent id (or a subagent id, which has the same shape).

    Raises:
        web.HTTPBadRequest: It isn't one; the reply names `field`.
    """
    if not isinstance(value, str) or not AGENT_ID_PATTERN.fullmatch(value):
        raise bad_request(f"{field} must be an agent id")
    return value


# A helper: it serves no route. (registry.py)
ROUTES = ()
