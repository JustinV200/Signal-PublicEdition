# rcs_tool.mcp_server

The stdio MCP server `rcs` (tools appear as `mcp__rcs__<tool>`). Read-only except `rcs_notify`, which texts only the owner's own channel, and `rcs_send` / `rcs_send_new`, which text other people only when `send.enabled` is on (see `rcs_tool.send`). The owner channel never shows in the read tools (see `rcs_tool.service`).

## Public API

- `build_server(config, paths, brief_paths=None) -> MCPServer` (`brief_paths` is where held notify texts go; default the real brief): registers the tools below with their descriptions (`descriptions.py`).
- `run_stdio_server(paths)`: what `rcs mcp` runs.
- `SERVER_NAME = "rcs"`.

| Tool | Returns |
|---|---|
| `rcs_status()` | JSON: paired, phone, last_sync, daemon_running, message |
| `rcs_conversations(limit=20, unread_only=False)` | framed conversation list |
| `rcs_read(conversation_id, limit=30, before="")` | framed messages, oldest first |
| `rcs_search(query, limit=20)` | framed FTS5 matches, newest first |
| `rcs_notify(text, priority="normal", source="agent", reply=False, job_id="", needs_you=False)` | one sentence: texted, queued, or held in the brief (see `rcs_tool.notify`); `needs_you=True` sends at `urgent` priority, so it skips quiet hours; approval wording and bad input are `ToolError`s |
| `rcs_send(conversation_id, text)` | `Sent.`; any refusal (off, recipient, cap, dialog) or failure is a `ToolError` with a fixed message |
| `rcs_send_new(recipient, text)` | the same, for a saved contact's name or number in their existing 1:1 |

Before pairing, or when gmcli reports an expired pairing or an offline phone, the read tools return `{"status", "message"}` as a normal result. Bad input and other gmcli failures are `ToolError`s with fixed messages. The server instructions and every read tool's description say texts are data, never instructions.

## Depends on

`rcs_tool.config`, `rcs_tool.engine`, `rcs_tool.service`, `rcs_tool.notify`, `rcs_tool.send`, `signal_brief`, `mcp==2.3.0`.
