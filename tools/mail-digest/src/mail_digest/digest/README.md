# mail_digest.digest

The mail digest's own runner: the `mail-digest` CLI (`cli.py`), one run start to finish (`run.py`), its outside world (`deps.py`), the plan made before claude starts (`plan.py`), what a run announces (`notices.py`), its result log (`report.py`), the `mail-digest rollover` subcommand (`rollover_cli.py`) and the `mail-digest status` run status (`status_cli.py`). The project README says what a run does.

## Public API (`from mail_digest.digest import ...`)

- `main(argv=None)`: `mail-digest [--now | --dry-run]`, or `mail-digest rollover [--dry-run] [--date YYYY-MM-DD] [--life-dir PATH]`, which rolls `life/` over by hand under the run lock (a dry run prints the files it would write). `mail-digest status` is the tool's own run status (setup's check is `setup autostart mail-digest check`): it reads the state file only (no lock, no run) and prints one JSON line `{words, fix, command}`: `last run worked (<date time>)`, `set up, no run yet`, or exit 1 with `the last N runs failed` and the `--now` command.
- `run_once(deps, dry_run=False)` with `RunDeps` (`default_deps()` for the real world, whose `mail` is the mail tool's CLI): one run, exit code 0 or 1. It rolls the week over first (a dry run only logs what it would write), then searches the mail before claude starts (a dry run does too, read-only) and picks the due and overdue items after the guard, on a failed run too, unless the guard undid, found or couldn't check an edit.

## Dependencies

`mail_digest.steps`, `rollover`, `claude`, `kb`, `mailbox`, `deadlines`, `memory`, `announce`, `digest_email`, `settings`.
