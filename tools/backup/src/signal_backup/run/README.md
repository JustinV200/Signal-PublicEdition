# run

One backup run and the commands around it.

## API (`signal_backup.run`)

- `run_backup(deps, if_due) -> RunOutcome`, `exit_code(outcome, if_due)`, `RunDeps`
- `configured_target`, `pick_target`, `open_restic`, `local_now`, `logged`
- `try_lock(path)`: a lock taken at once or not at all
- `register`: `run`, `init`, `target set|sign-in`, `adopt`, `status`, `check`, `snapshots`

State it writes in `.state/`: `status.json` (the brief reads it), `run-state.json` (tonight's
snapshot, so a target failure is retried without a new one), `forgotten.json`, `readback.json`,
`sizes.json`, `left-out.json`, `backup.log`.

Retention is 7 daily, 4 weekly, 3 monthly. The storage cap (`retention.py`) only warns.

## Depends on

`parts`, `staging`, `engine`, `key`, `target`, `config`, and `signal-jsonstate`.
