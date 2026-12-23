"""build_server: the sessions MCPServer with every tool registered.

Tool behaviour lives in tools/ and model-facing text in descriptions/; this
file only names the tools and wires them up, so tests can build the same
server around a fake daemon. (Named app.py to avoid confusion with the MCP
SDK's own `mcp.server` package.)
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from claude_sessions import __version__
from claude_sessions.config import Settings
from claude_sessions.mcp.descriptions import agent_tools as agent_text
from claude_sessions.mcp.descriptions import approval_tools as approval_text
from claude_sessions.mcp.descriptions import helper_tools as helper_text
from claude_sessions.mcp.descriptions import progress_tools as progress_text
from claude_sessions.mcp.descriptions import question_tools as question_text
from claude_sessions.mcp.descriptions import session_tools as session_text
from claude_sessions.mcp.descriptions import wait_tools as wait_text
from claude_sessions.mcp.descriptions.server import SERVER_INSTRUCTIONS
from claude_sessions.mcp.tools import (
    AgentTools,
    ApprovalTools,
    DaemonCall,
    HelperTools,
    ProgressTools,
    QuestionTools,
    RepoLookup,
    SessionTools,
    WaitTools,
)
from claude_sessions.models import has_other_sources

# Claude Code names the tools mcp__sessions__<tool>; the .mcp.json key must match.
SERVER_NAME = "sessions"

_READ_ONLY = ToolAnnotations(read_only_hint=True)


@dataclass(frozen=True)
class _ToolSpec:
    """One tool to register: its MCP name, handler, description and hints."""

    name: str
    handler: Callable[..., Awaitable[str]]
    description: str
    annotations: ToolAnnotations | None = None


class _SessionsServer(MCPServer):
    """MCPServer, except that report_progress refuses a needs_* flag it doesn't have.

    The SDK drops unknown arguments without a word, so an agent using an earlier name
    would think it had said it needs the owner, and would even clear its flag.
    """

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        """MCPServer.call_tool, after that check. Raises ToolError for such a flag."""
        unknown = [key for key in arguments if key.startswith("needs_") and key != "needs_owner"]
        if name == "report_progress" and unknown:
            raise ToolError(
                f"report_progress has no argument {unknown[0]}; nothing was reported. To say "
                "you need the owner, pass needs_owner."
            )
        return await super().call_tool(name, arguments, context)


def build_server(settings: Settings, call_daemon: DaemonCall) -> MCPServer:
    """Create the sessions MCP server.

    Args:
        settings: Repo roots and search depth, for the tools that find repos.
        call_daemon: Sends one request to the (running) daemon; tests pass a fake.

    Returns:
        The server, ready for run("stdio") or an in-process mcp.Client.
    """
    lookup = RepoLookup(settings)
    specs = (
        *_session_specs(SessionTools(lookup, call_daemon)),
        *_agent_specs(AgentTools(lookup, call_daemon)),
        _ToolSpec(
            "answer_approval",
            ApprovalTools(call_daemon).answer_approval,
            approval_text.ANSWER_APPROVAL,
        ),
        _ToolSpec(
            "answer_question",
            QuestionTools(call_daemon).answer_question,
            question_text.ANSWER_QUESTION,
        ),
        _ToolSpec(
            "report_progress",
            ProgressTools(call_daemon).report_progress,
            progress_text.REPORT_PROGRESS,
        ),
        *_wait_specs(WaitTools(call_daemon)),
        # With only Claude on, managers have subagents and see the tools they always had.
        *(_helper_specs(HelperTools(call_daemon)) if has_other_sources() else ()),
    )
    server = _SessionsServer(SERVER_NAME, instructions=SERVER_INSTRUCTIONS, version=__version__)
    for spec in specs:
        # Results are JSON text, so no structured output schema.
        server.add_tool(
            spec.handler,
            name=spec.name,
            description=spec.description,
            annotations=spec.annotations,
            structured_output=False,
        )
    return server


def _session_specs(tools: SessionTools) -> tuple[_ToolSpec, ...]:
    """The original session tools, in the order tools/list reports them."""
    text = session_text
    return (
        _ToolSpec("list_repos", tools.list_repos, text.LIST_REPOS, _READ_ONLY),
        _ToolSpec("list_sessions", tools.list_sessions, text.LIST_SESSIONS, _READ_ONLY),
        _ToolSpec("start_session", tools.start_session, text.START_SESSION),
        _ToolSpec("send_to_session", tools.send_to_session, text.SEND_TO_SESSION),
        _ToolSpec("session_status", tools.session_status, text.SESSION_STATUS, _READ_ONLY),
        _ToolSpec("resume_session", tools.resume_session, text.RESUME_SESSION),
        _ToolSpec("stop_session", tools.stop_session, text.STOP_SESSION),
        _ToolSpec(
            "list_managed_sessions",
            tools.list_managed_sessions,
            text.LIST_MANAGED_SESSIONS,
            _READ_ONLY,
        ),
    )


def _wait_specs(tools: WaitTools) -> tuple[_ToolSpec, ...]:
    """The wait tools for main and managers (spec 7.18)."""
    return (
        _ToolSpec("wait_for", tools.wait_for, wait_text.WAIT_FOR),
        _ToolSpec("cancel_wait", tools.cancel_wait, wait_text.CANCEL_WAIT),
    )


def _helper_specs(tools: HelperTools) -> tuple[_ToolSpec, ...]:
    """A manager's helper tools (spec 7.17)."""
    return (
        _ToolSpec("start_helper", tools.start_helper, helper_text.START_HELPER),
        _ToolSpec("move_off_local", tools.move_off_local, helper_text.MOVE_OFF_LOCAL),
    )


def _agent_specs(tools: AgentTools) -> tuple[_ToolSpec, ...]:
    """Main's agent-tree tools, in the order tools/list reports them."""
    text = agent_text
    return (
        _ToolSpec("list_tree", tools.list_tree, text.LIST_TREE, _READ_ONLY),
        _ToolSpec("create_manager", tools.create_manager, text.CREATE_MANAGER),
        _ToolSpec("message_agent", tools.message_agent, text.MESSAGE_AGENT),
        _ToolSpec("stop_and_send", tools.stop_and_send, text.STOP_AND_SEND),
        _ToolSpec("compact_agent", tools.compact_agent, text.COMPACT_AGENT),
        _ToolSpec("clear_agent", tools.clear_agent, text.CLEAR_AGENT),
        _ToolSpec("remove_manager", tools.remove_manager, text.REMOVE_MANAGER),
        _ToolSpec(
            "list_live_sessions", tools.list_live_sessions, text.LIST_LIVE_SESSIONS, _READ_ONLY
        ),
        _ToolSpec("adopt_session", tools.adopt_session, text.ADOPT_SESSION),
    )
