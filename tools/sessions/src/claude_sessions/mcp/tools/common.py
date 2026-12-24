"""Plumbing every sessions MCP tool class shares: the daemon call, error mapping and JSON results.

Expected failures become ToolError, so the calling model gets a plain-text
error result it can act on. Results are compact JSON without null fields, to
keep the calling model's context small.
"""

import json
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError

from claude_sessions.approvals import PermissionModeError
from claude_sessions.ipc import (
    DaemonNotRunningError,
    DaemonRequestError,
    DaemonStartError,
    ProtocolError,
)
from claude_sessions.repos import RepoNotFoundError

# (op, args) -> result. The real one starts the daemon if needed (ipc.call_running_daemon).
DaemonCall = Callable[[str, dict[str, Any]], Awaitable[Any]]
PermissionMode = Literal["default", "acceptEdits", "plan"]

_EXPECTED_ERRORS = (
    RepoNotFoundError,
    PermissionModeError,
    ProtocolError,
    DaemonRequestError,
    DaemonNotRunningError,
    DaemonStartError,
    TimeoutError,
    OSError,
)


async def guarded[T](work: Awaitable[T]) -> T:
    """Await work, turning expected failures into ToolError with their message.

    Raises:
        ToolError: work raised one of the expected failures.
    """
    try:
        return await work
    except _EXPECTED_ERRORS as error:
        raise ToolError(str(error) or type(error).__name__) from error


async def call_json(call_daemon: DaemonCall, op: str, args: dict[str, Any]) -> str:
    """Run one daemon op and return its result as JSON text.

    Raises:
        ToolError: The daemon refused or couldn't be reached.
    """
    return to_json(await guarded(call_daemon(op, args)))


def mark_owners_own(node: Any) -> Any:
    """node with "owners_own": true when it is one of the owner's named managers.

    The daemon's node says which one in `named`; this says what that means to main, plainly.
    Anything that is not such a node comes back as it was.
    """
    if isinstance(node, dict) and node.get("named") is not None:
        return {**node, "owners_own": True}
    return node


def to_json(data: Any) -> str:
    """Tool results are compact JSON with null fields dropped, to spare the model's context."""
    return json.dumps(_without_nulls(data), separators=(",", ":"), ensure_ascii=False)


def _without_nulls(data: Any) -> Any:
    """data with every None-valued dict key removed, at any depth."""
    if isinstance(data, dict):
        return {key: _without_nulls(value) for key, value in data.items() if value is not None}
    if isinstance(data, list):
        return [_without_nulls(item) for item in data]
    return data
