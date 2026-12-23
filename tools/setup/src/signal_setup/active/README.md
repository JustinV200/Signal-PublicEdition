# active

Each tool's **Active** switch (M2 plan, D3 and D4). Setup keeps it and enforces it; the console's Settings > Tools runs `setup active` and shows each row's `active` from `setup status --json`.

```
setup active <tool> on|off [--with-needs] [--with-dependents] [--json]
```

- **off:** the tool's scheduled tasks or systemd units are disabled and stopped (as `setup autostart <tool> off --stop`). Its MCP servers leave `enabledMcpjsonServers` and join `disabledMcpjsonServers` in `.claude/settings.local.json`, and the servers, allow rules and hooks setup added for it come out through the wiring ledger (`wiring/toggle.py`). Entries the owner made by hand stay, except its servers' approval. Settings, data and the setup record stay.
- **on:** the reverse. The tool is wired back in, its servers come off the disabled list, and only the tasks that were enabled at off are enabled again (off records them in `.setup/active.json`), so a task the owner had turned off with `setup autostart` stays off; a logon daemon is started now. A task that was never registered stays unregistered.
- **needs:** on for a tool whose `needs` (data/tools.json, followed all the way) are off changes nothing and lists them, unless `--with-needs` turns them on too. Off for a tool other Active tools need does the same, unless `--with-dependents` turns those off too.
- **No switch:** console, setup, publish and phone-app (spec 7.5). sessions can't be switched off (D4). A tool that isn't set up has no switch.
- `setup wire` leaves inactive tools out (`wiring.build_plan`'s `inactive`), so it never puts their servers or hooks back.
- A tool found set up by hand (detect.py) gets its assumed record saved when it's switched, so it stays set up while off.

Exit codes: 0 done, 1 Task Scheduler refused or a config file was left alone, 2 refused (the reason is printed), 3 blocked by needs or dependents (`blocked_by`).

## Files

- `state.py`: `.setup/active.json`, `{"inactive": [tool id], "enabled_tasks": {tool id: [task]}}`; a tool not listed is Active.
- `needs.py`: the switched-off needs of a tool, and the Active tools that need it.
- `switch.py`: one switch, end to end.
- `command.py`: the CLI output (words or `--json`: `{tool, active, switched, blocked_by, messages}`).

## Depends on

`signal_setup.autostart` (the tasks), `signal_setup.wiring` (the config files), `signal_setup.detect`, `progress` and `registry`.

## Known gaps

- Off stops what autostart lists. A tool whose daemon an MCP server starts on demand (audiohub, whiteboard) keeps a running daemon until it exits or the PC restarts; its server is gone from new sessions, and the sessions daemon's reload (d04) drops it from live ones.
- usage's status line (in the user's own settings) stays when usage is off.
