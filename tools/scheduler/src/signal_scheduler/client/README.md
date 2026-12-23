# client

How the scheduler reaches the rest of Signal without importing it (phase 2 plan D14).

- `DaemonClient(state_dir, port)`: `call(op, args)`, one NDJSON request per loopback connection to the sessions daemon with its token (`tools/sessions/.state/token`). A copy of rcs's `main_link/client.py`; `DaemonError` covers no token file, nothing answering, no usable reply and refusals. `stream(op, args)` sends one streaming request (`subscribe`) and yields every line after the reply with no read timeout, never writing again (a subscriber's byte ends its stream); the stream ending, an error line or a broken connection raise `DaemonError`.
- `run_tool(tool, args, timeout=None) -> ToolResult`: runs `uv run --project tools/<tool> --frozen --no-sync <tool> <args>` from the repo root, with no window on Windows. `ToolCliError` when it can't start or runs past the timeout (60 s unless given). `ToolRunner` is its type; tests pass fakes.

Depends on: `paths`, the standard library.
