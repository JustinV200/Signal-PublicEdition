# tool_switches

The console's side of Settings > Tools' switches (spec 7.5). **Active** is setup's (`setup active`); the console keeps **Show tab** and which switches the owner has touched.

- `defaults.py`: the Show tab default per switchable tool, and which tools have which switch (sessions: Show tab only; contextmeter, agentguard, agents, copytone: Active only). A drift test checks it against setup's `tools.json`.
- `store.py`: `.state/tool-switches.json`, `{tool: {showTab, touched}}`. A default applies until the switch is flipped, then the saved choice sticks.
- `setup_json.py`: runs the setup CLI through `setup_cli`'s runner and reads its JSON: `read_setup(runner, args)` (`status --json`, `list`) and `run_active(runner, tool, ...)` (`active <tool> on|off --json` with fixed flags); `run_setup_write(runner, args)` (an exclusive write, e.g. `autostart <tool> off`, returning its JSON); `parse_json_output(lines)` finds the JSON in a command's output lines; `SetupFailed` carries the CLI's own words.
- `view.py`: `switch_rows(health, needs, descriptions, path)` (needs and descriptions come from the registry, so no `setup list` call), the rows of `GET /api/tools/switches` (name, description, set up, Active, Show tab, needs, dependents, switches).

The routes are `server/routes/tools/switches.py`. Depends on `state_files` and `setup_cli`.
