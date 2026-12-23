# schedule

Run times: expand set times or every-N-hours into a list, find the next run, describe both in words, and talk to the Windows scheduled task or the Linux systemd timer.

- Public API (`__init__.py`): `plan_times`, `plan_for`, `next_run`, `schedule_words`, `slot_words`, `pause_words`, `gap_warnings`, `real_time_warnings` and `next_real_run` (the scheduled job's own times against the settings', `real.py`) (pure: callers pass `now`, an aware local time), and the task side: `read_task_state`, `read_task_slots` (run times with their days; read only), `start_task`, `save_with_task`, `TaskError`, `install_schedule` (setup's schedule step on Linux), `service_is_running`.
- `task.py` is the only code that runs PowerShell, always through a `Runner` (argv, timeout) so tests pass a fake. `save_with_task` sets the task's triggers (`install-schedule.ps1 -TriggersOnly`) before saving `config.toml`; a missing task still saves.
- `backend.py` is the one platform switch. `timer.py` does the same for `signal-jobhunt.timer`; `install.py` writes the service's drop-in (hides the vault, run time limit) and installs the unit.
- Depends on: `settings`, `paths`, `run` (`vault_folders`, imported when installing).
