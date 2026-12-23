"""Public API of claude_sessions.agents.jsonrpc: JSON-RPC over a child process's stdio."""

from claude_sessions.agents.jsonrpc.peer import (
    METHOD_NOT_FOUND,
    JsonRpcError,
    JsonRpcPeer,
    PeerClosed,
)

__all__ = ["METHOD_NOT_FOUND", "JsonRpcError", "JsonRpcPeer", "PeerClosed"]
