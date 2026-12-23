"""Public API of claude_sessions.agents.claude: the Claude Code adapter over claude-agent-sdk.

Only this package imports claude_agent_sdk, so the daemon's session logic works
with agent-neutral events and a fakeable client. It also passes on the SDK's
transcript listing, which repos uses to find past Claude Code sessions.
"""

from claude_agent_sdk import SDKSessionInfo, get_session_info, list_sessions

from claude_sessions.agents.claude import pdeathsig_exec
from claude_sessions.agents.claude.adapter import ClaudeAdapter, ClaudeSession
from claude_sessions.agents.claude.client import ClientFactory, SessionClient, create_sdk_client
from claude_sessions.agents.claude.options import SETTING_SOURCES, build_options
from claude_sessions.agents.claude.permissions import DENIED_MESSAGE, make_can_use_tool
from claude_sessions.agents.claude.rooms import OwnerSettings, read_owner_settings
from claude_sessions.agents.claude.sign_in import is_signed_in
from claude_sessions.agents.claude.translate import ClaudeTranslator
from claude_sessions.agents.mcp_servers import room_server_names

__all__ = [
    "DENIED_MESSAGE",
    "SETTING_SOURCES",
    "ClaudeAdapter",
    "ClaudeSession",
    "ClaudeTranslator",
    "ClientFactory",
    "OwnerSettings",
    "SDKSessionInfo",
    "SessionClient",
    "build_options",
    "create_sdk_client",
    "get_session_info",
    "is_signed_in",
    "list_sessions",
    "make_can_use_tool",
    "pdeathsig_exec",
    "read_owner_settings",
    "room_server_names",
]
