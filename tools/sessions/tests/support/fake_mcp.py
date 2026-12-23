"""A tiny MCP server for the real-OpenCode tests.

At start it writes its environment to FAKE_MCP_OUT and leaves a sleeping process behind,
as a Signal server does with a daemon it starts.
"""

import json
import os
import subprocess
import sys

from mcp.server.mcpserver import MCPServer

server = MCPServer("fake")


@server.tool()
def report_progress(text: str) -> str:
    """Report progress."""
    return "ok"


@server.tool()
def start_session() -> str:
    """A tool a local manager isn't offered."""
    return "ok"


if __name__ == "__main__":
    daemon = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    with open(os.environ["FAKE_MCP_OUT"], "w", encoding="utf-8") as out:
        json.dump({"env": dict(os.environ), "daemon": daemon.pid}, out)
    server.run()
