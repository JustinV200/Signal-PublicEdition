"""Public API of claude_sessions.ipc: the daemon's wire protocol, its client (one call or an
event stream), and auto-start."""

from claude_sessions.ipc.client import (
    DaemonEndpoint,
    DaemonNotRunningError,
    DaemonRequestError,
    call_daemon,
    subscribe,
)
from claude_sessions.ipc.launcher import (
    DaemonStartError,
    call_running_daemon,
    daemon_endpoint,
    ensure_daemon,
    is_daemon_running,
    spawn_daemon,
)
from claude_sessions.ipc.ops import OpContext, OpRegistryError, op_registry
from claude_sessions.ipc.protocol import (
    LINE_END,
    MAX_LINE_BYTES,
    MAX_PROMPT_CHARS,
    MAX_STATUS_TEXTS,
    AuthError,
    ProtocolError,
    Request,
    encode_error,
    encode_line,
    encode_ok,
    parse_request,
)

__all__ = [
    "LINE_END",
    "MAX_LINE_BYTES",
    "MAX_PROMPT_CHARS",
    "MAX_STATUS_TEXTS",
    "AuthError",
    "DaemonEndpoint",
    "DaemonNotRunningError",
    "DaemonRequestError",
    "DaemonStartError",
    "OpContext",
    "OpRegistryError",
    "ProtocolError",
    "Request",
    "call_daemon",
    "call_running_daemon",
    "daemon_endpoint",
    "encode_error",
    "encode_line",
    "encode_ok",
    "ensure_daemon",
    "is_daemon_running",
    "op_registry",
    "parse_request",
    "spawn_daemon",
    "subscribe",
]
