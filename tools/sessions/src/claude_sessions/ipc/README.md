# ipc

The daemon's wire protocol, its client, and auto-start.

- Protocol: newline-delimited UTF-8 JSON over loopback TCP (127.0.0.1:8766). A lone surrogate, which UTF-8 can't carry, is sent as `?`.
  - Request: `{"op", "args", "token"}`; the token is checked first, with `hmac.compare_digest`. Reply: `{"ok": true, "result"}` or `{"ok": false, "error"}`.
  - Both ends validate every request against the op registry: the op name, argument names and types, a 1 MiB line cap, a 100,000-character prompt cap, and each argument's own check (the id format, `last_n` of 0-10, the permission mode).
- Op registry (`ops/`): each op is one file, `ops/<group>/<op>.py`, defining `OP = OpSpec(name, args, handler)`. `op_registry()` finds them with `pkgutil`, so adding an op touches only its own file; the registry itself is the list of ops. The daemon loads it at start, so a module without `OP` or a duplicate op name stops the daemon there. See `ops/README.md`.
- `add_sender(op, args, sender)` (`sender.py`): puts the caller's name on every op that takes `sender`, replacing any there. The MCP server names its agent (`outside` without one); the CLI only in an agent's shell; the console names nobody.
- `DaemonEndpoint(host, port, token)`, `daemon_endpoint(settings)`: the address plus the token read from `.state/token` (`.state/token-<port>` for a non-default port). With no token file, the daemon counts as not running.
- `call_daemon(endpoint, op, args)`: one request. Raises `DaemonNotRunningError`, `DaemonRequestError`, `ProtocolError` or `TimeoutError`.
- `subscribe(endpoint, client)`: an async iterator over the event stream (the `subscribe` op): snapshot lines, then live events, one JSON object per line, with no reply timeout once subscribed. It ends when the daemon closes the stream and raises `DaemonRequestError` if the daemon drops it as too slow. Event shapes are in `daemon/events/README.md`.
- `ensure_daemon(settings)`: start `python -m claude_sessions serve` in the background if nothing answers, then wait up to 20 s for `ping`.
  - On Linux, when this checkout's `signal-sessions.service` is installed and the port is the default, systemd starts it instead (`unit_start.py`); if it can't be asked or refuses, that is an `OSError`, never a second daemon.
  - It starts nothing while Signal is off for a move to another PC (`claude_sessions.moved_away`); `sessions serve` then exits 0 without serving.
  - If the port answers but refuses the token, or answers with something that isn't the daemon, it raises `DaemonStartError` at once rather than starting a daemon that can't bind.
- `call_running_daemon(settings, op, args)`: sends the request straight away; only when nothing answers does it run `ensure_daemon` and retry once.
  - Flags are `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`, plus `CREATE_BREAKAWAY_FROM_JOB` when the parent's job allows it.
  - `DETACHED_PROCESS` isn't used: it gives every `claude.exe` child its own visible console window.
  - Output goes to `.state/daemon.log`.

Depends on: `config`, `approvals`, `tokens`. Op handlers act on `daemon`'s `SessionManager`, imported for type checking only.
