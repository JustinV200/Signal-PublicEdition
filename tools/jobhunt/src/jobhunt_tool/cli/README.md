# cli

The `jobhunt` command line (argparse). `main.py` wires arguments, `commands.py`, `notes_commands.py`, `questions_commands.py`, `run_commands.py` and `helper_commands.py` run them, `show.py` builds the `show --json` object.

- Entry point: `jobhunt_tool.cli.main:main`. Exit 0 ok, 1 refused (`jobhunt: <words>` on stderr), 2 usage, 3 conflict (`questions answer`: profile.md already has a different answer). `questions answer --id Q --from-home` (the console's Home hook) saves only when Home holds jobhunt's own wait for Q, answered with that value.
- Commands: `show`, `config set`, `notes add|remove|list`, `run-context --out PATH`, `plan`, `applicant` (the `[applicant]` values as JSON), `search-plan` (the board scan's patterns as JSON), `questions list|add|answer|skip|sync` (`questions_commands.py`, JSON out), `schedules [--json]` and `schedules <action> <id>` (`schedules.py`), `run [-DryRun]`, `status`, `stop`, `runner take [--no-other-pc]`, `install-schedule` (`run_commands.py`), `account`, `scan-boards`, `tailor-resume` (`helper_commands.py`).
- `show` reads the scheduled task's state; `config set` changes the task's triggers before saving when the run times or days change.
- Depends on: `settings`, `notes`, `questions`, `schedule`, `contract`, `run_context`, `run`, `one_pc`, `errors`, `paths`.
