# cli

The `scheduler` command: `list|show|add|edit|pause|resume|delete|run|history|preview|check [--json]` and `commands list|set`. `main.py` checks the write token and `--creator` before any write command runs (`commands set` included, so a refused one never shows its dialog), so a refused write changes nothing.

- `read_commands.py`: `list`, `show`, `history`, `preview` (no token). `preview --json` prints `describe`, `next_runs` and `checked` (how an event trigger is checked, from its kind: `{"method": "subscribe"}` or `{"method": "poll", "minutes": N}`; null for time).
- `write_commands.py`: `add` and `edit` validate with the stored items in the check context (`edit` under the store lock), so a chain trigger must follow an existing schedule and mustn't close a loop.
- `check_command.py`: `scheduler check`, the one-line JSON health line `setup status` reads. Exit 0 `{"words": "daemon running · N schedules, next 08:00"}`; exit 1 with `words`, `fix` and `command` when the daemon isn't running or there's no write token.
- `commands_command.py`: `commands list` (no token) prints the allowed commands with `state` (`approved`, `not_approved`, `changed`) and `approved_at`, never the hashes; `commands set` reads a list as JSON on stdin and runs the guarded setter (`commands/`).
- **API:** `main(argv, env)`, `CliEnv` (state folder, environment, stdin/stdout, now, zone, settings, config file, the dialog).
- **Depends on:** `store`, `history`, `validate`, `items`, `triggers`, `commands`, `daemon`.
