# usage_poll

The console's background timer for tools/usage. About every 5 minutes it runs `usage poll` (which runs `claude -p "/usage"` and stores the readings), so the header and the Usage page stay current with no agent running.

- `poller.py`: `run_usage_poller()` loops forever (started in `server/serve.py` beside the setup refresher); `poll_once()` is one run. It uses `run_tool_cli(..., is_background=True)`: one process at a time, below-normal priority, a 90 s limit, never overlapping (the next wait starts only after a run ends). The tool throttles itself to its `poll_minutes`, so a console restart doesn't poll twice. A failure is logged once until it changes.

Depends on `server/tool_pages/frame` for the CLI helper. It never imports the usage tool.
