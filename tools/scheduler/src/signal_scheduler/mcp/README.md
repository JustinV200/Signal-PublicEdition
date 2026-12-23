# mcp

The scheduler's MCP server (`scheduler mcp`, server name `scheduler`): the tools main uses to make schedules.

- `schedule_list`, `schedule_add`, `schedule_edit`, `schedule_pause`, `schedule_resume`, `schedule_delete`, `schedule_run` and `schedule_preview`.
- Each one is a `scheduler` CLI call run in this process (`cli_call.py`), creator `main`, so the validator, the token gate and the store are the CLI's own. A write reads `.state/token` at that moment, never earlier (the daemon rewrites it at each start); with no token file the write is refused in words.
- A bad item comes back as an error listing each field's problem in words, and nothing is saved.
- Every add or edit is logged to the brief through the brief CLI ("main added a schedule: Weekdays at 8:00 AM, prompt to main"). If the brief can't be reached the tool still succeeds and says so.
- Item text (names, prompts, texts) comes back inside `<untrusted_schedule_content>` (`frame.py`).
- `owner` defaults to `main`. An `agent:<id>` owner or a `message_agent` action is refused here: agent waits come only from the sessions daemon with the token (D14).

Public API: `SERVER_NAME`, `build_server(state_dir, runner)`, `run_stdio_server()`.
Depends on: `cli`, `store`, `notify`, `client`, `actions`, `triggers`, and the `mcp` SDK (the only dependency).

Add it to `.mcp.json` from `.mcp.example.json` (setup's wire does this).
