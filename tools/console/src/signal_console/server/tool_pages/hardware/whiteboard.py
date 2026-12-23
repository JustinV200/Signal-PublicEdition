"""The Whiteboard page's data: only where its files are.

`view` returns `{}`: the page reads the shell's `board` slice (SSE), and the frame polls `view`
every 10 s, which a provider read of the daemon would repeat for nothing. The provider exists
so discovery and the frame's page read see one. `advanced` is the saves folder and daemon log.
"""

from typing import Any

from signal_console.server.tool_pages.frame import ProviderContext

STATE_FOLDER = "tools/whiteboard/.state"


class WhiteboardProvider:
    """Provides the Whiteboard page."""

    tool = "whiteboard"

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """Nothing: the page reads the shell's board slice."""
        return {}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{saves_folder, daemon_log}`: repo-relative paths."""
        return {
            "saves_folder": f"{STATE_FOLDER}/boards",
            "daemon_log": f"{STATE_FOLDER}/daemon.log",
        }


PROVIDER = WhiteboardProvider()
