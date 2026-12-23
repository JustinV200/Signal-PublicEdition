# tool_pages/frame

The server half of the tool page frame: what every page reads, whatever the tool.

- `contract.py`: `Provider` (`tool`, `async view(ctx)`, `async advanced(ctx)`), `ProviderContext` (repo root, setup runner, daemon client, the tool's activity, a clock) and `ToolReadError(words, fix, command)`.
- `tool_cli.py`: `tool_argv(project, command, *args)` (`uv run --project tools/<project> --frozen --no-sync ...`), `run_tool_cli(argv, is_background=False)` (20 s limit; `ends_group=True` kills the whole process group off Windows; `is_background` runs it at below-normal priority; `ToolReadError` when uv is missing or it times out) and `last_line`.
- `registry.py`: `load_registry()` reads setup's `tools.json` as data (MCP servers, hook events, needs); `servers_to_tools`; `skill_owners` (each tool skill's name mapped to its tool's display name).
- `status.py`: `read_status(...)` (reads through `signal_console.setup_snapshot`'s cache, which no longer lives here) builds the `status` part, `shown_words(row)` is the web's `shownHealth` rule in words. The part carries the scheduled task by its own name with its `when`, and `log` (from `log_files.py`).
- `log_files.py`: `LOG_FILES` (tool id to its main log, repo-relative) and `log_file(tool, repo_root)` (the path only when the file exists).
- `settings.py`: `read_settings` (`setup config <tool> --list`; `[]` for a tool with no settings) and `save_settings` (`--set` pairs, setup's JSON back as printed).
- `activity.py`: `ActivityLog(folder)` (`.state/activity/<tool>.jsonl`, newest 200 kept, 20 per read (more when rows share a time), `before=` pages back; tool id checked, text cleaned), `ToolActivity`, `clean_text`; rows may carry optional tags (cleaned like the text).
- `recorder.py`: `ActivityRecorder.observe(name, data)`, an `EventHub` observer: page chats (`sent`, `reply`), approvals (`asked`, `allowed`, `denied`; under the server's tools and `sessions`) and the agent tree (`started`, `progress`, `removed`; under `sessions`).
- `parts.py`: `read_part(read)` turns one read into `{ok, data}` or `{ok: false, error, fix?, command?, code?}`.

Row kinds written elsewhere: the routes write `saved`, `setup`, `cancelled` and `switched`; providers write `reading` (usage), `moved`/`done`/`failed`/`cancelled` (chamber).
