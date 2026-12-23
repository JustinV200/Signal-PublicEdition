"""The vault's MCP tools: list_credentials, fill_login and request_login (desktop server only).

Docstrings here are the descriptions the model reads.
"""

import sys

from mcp.server.mcpserver import MCPServer

from browser_tool import actions
from browser_tool.server.tool_runner import ToolRunner


def register_credential_tools(server: MCPServer, runner: ToolRunner) -> None:
    """Register list_credentials, fill_login and request_login on `server`."""
    tool = server.tool(structured_output=False)

    @tool
    async def list_credentials() -> str:
        """List saved logins (id, site, username hint). Secrets are never shown."""
        return await runner.run("list_credentials", actions.list_credentials)

    @tool
    async def fill_login(credential_id: str, submit: bool = False) -> str:
        """Fill the login form on the current page from the vault; returns only ok or a reason.

        The vault checks the site matches the credential. You never see the
        password. Set submit=true to also submit the form.
        """
        return await runner.run("fill_login", actions.fill_login, credential_id, submit)

    async def request_login(credential_id: str, name: str, origin: str) -> str:
        """Ask the owner to save a new login in the vault.

        This opens the vault's own window on their PC, where they type the username and
        password themselves, then Save and Windows Hello. You never supply or see them, and
        there is no password parameter. Use only when the owner asked you to save a login.
        Returns "added <id>: ..." or "not added: <reason>" (cancelled, timed_out, exists,
        locked, busy, invalid, no_vault, ...). Can wait up to about 5 minutes.
        """
        return await runner.run("request_login", actions.request_login, credential_id, name, origin)

    if sys.platform != "win32":  # Linux unlocks with the passphrase, not Windows Hello
        request_login.__doc__ = request_login.__doc__.replace(
            "Windows Hello", "the vault passphrase"
        )
    tool(request_login)
