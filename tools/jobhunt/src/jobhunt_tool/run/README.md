# run

The job run on Linux, the counterpart of run.ps1, status.ps1 and stop.ps1.

- `do_run(dry_run)`: `jobhunt run`. A real run happens only inside `signal-jobhunt.service`; by hand it asks systemd to start it. Under the run lock it refuses when this PC doesn't apply (one_pc), the vault can be read, or an application list (applications.csv, owner-applied.csv) is behind GitHub's or the old PC's. Then it makes the run's copy of the runbook and runs claude.
- `read_status()`: `jobhunt status`, both systems: status.ps1's words and codes plus `going`.
- `stop_run()`: `jobhunt stop`.
- `missing_applied(ours, theirs)`, `vault_folders(environ, home)`.

`log_lines.py` holds the words shared with the PowerShell scripts.

Depends on: `one_pc`, `schedule`, `questions`, `run_context`, `signal_brief`, `signal_jsonstate`.
