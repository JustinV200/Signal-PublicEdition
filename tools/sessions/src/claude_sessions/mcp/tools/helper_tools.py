"""HelperTools: the behaviour behind a manager's helper tools (daemon.helpers).

The daemon learns which manager asks from the sender the MCP server fills in, never from
the model.
"""

from typing import Literal

from claude_sessions.mcp.tools.common import DaemonCall, call_json


class HelperTools:
    """Backs the helper tools. Tool parameters are named as the tools' schemas show them."""

    def __init__(self, call_daemon: DaemonCall) -> None:
        """Args: call_daemon: Sends one request to the (running) daemon; tests pass a fake."""
        self._call_daemon = call_daemon

    async def start_helper(
        self,
        job: Literal["building", "reviewing", "planning", "design"],
        prompt: str,
        size: Literal["small", "normal", "hard"] = "normal",
        model: str = "",
        prefer: Literal["", "local", "best"] = "",
        builder_model: str = "",
    ) -> str:
        """See descriptions.helper_tools.START_HELPER."""
        optional = {"model": model, "prefer": prefer, "builder_model": builder_model}
        args = {"job": job, "prompt": prompt, "size": size}
        args |= {key: value.strip() for key, value in optional.items() if value.strip()}
        return await call_json(self._call_daemon, "start_helper", args)

    async def move_off_local(self, id: str, reason: str) -> str:
        """See descriptions.helper_tools.MOVE_OFF_LOCAL."""
        args = {"id": id, "reason": reason.strip()}
        return await call_json(self._call_daemon, "move_off_local", args)
