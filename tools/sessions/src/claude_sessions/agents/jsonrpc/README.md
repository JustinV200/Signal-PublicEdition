# agents.jsonrpc

A child process spoken to in JSON-RPC, one JSON object per line. Used by `agents.acp`,
and by `agents.codex`.

Public API: `JsonRpcPeer(argv, cwd, env, on_request, on_notification)` with `start`, `call`,
`notify`, `wait_closed`, `close`; `PeerClosed`, `JsonRpcError`, `METHOD_NOT_FOUND`.

`close()` closes stdin and waits. It kills nothing: use `agents.agent_process.close_process`.

Depends on the standard library only.
