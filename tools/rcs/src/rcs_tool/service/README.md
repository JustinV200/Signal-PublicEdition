# rcs_tool.service

The operations the MCP server and the CLI both run, and the health checks the daemon shares.

## Public API

- `ReadService(engine, paths)`: `conversations(limit, unread_only)`, `read(conversation_id, limit, before)`, `search(query, limit)`. Each returns framed text (`rcs_tool.views`). Bad input raises `ValueError`. Before pairing, or when gmcli reports an expired pairing or an offline phone, it returns `plain_status(kind)` (`{"status", "message"}`) instead of failing. Other gmcli failures raise `EngineError`. The owner channel is hidden: left out of `conversations` and `search`, and `read` of its id raises `EngineError(NOT_FOUND)`, the same as a missing id.
- `check_health(engine, paths) -> Health(paired, needs_repair, phone_unreachable, phone, last_sync_ms, disconnected)` from `gmcli doctor`, skipped when there's no session yet.
- `status_report(engine, paths, poll_interval_s, now) -> dict`: what `rcs_status` returns (paired, phone, last sync, daemon running, a hint). Never raises for engine failures.
- `write_heartbeat(paths, now)` (daemon) and `daemon_running(paths, now, poll_interval_s)` (status).

Ids are checked against a pattern with no leading `-`, and user text always follows `--` on gmcli's command line.

## Depends on

`rcs_tool.config`, `rcs_tool.engine`, `rcs_tool.owner` (`load_channel_id`), `rcs_tool.views`, `signal_jsonstate`.
