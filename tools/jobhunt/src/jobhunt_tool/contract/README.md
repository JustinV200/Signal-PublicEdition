# contract

jobhunt's side of the schedules contract (v2, spec 7.18): the rows the console's Scheduler page lists and the actions it sends.

- Public API (`__init__.py`): `schedules_json(settings, task_state, now, task_times=None)` (pure rows; each row's `changed_outside` is words when `task_times`, read by `schedule.read_task_times`, differs from the settings' run times, else null) and `run_action(action, schedule_id, when, options, runner)` (pause, resume, run, remove, set).
- Times mode gives one row per run time (`at-0900`); every mode gives one `every` row with an `every-hours` option. Days and the end time are edited on the Job hunt page.
- Actions print one line of words and return 0; a refusal raises `Refused` (the CLI prints `jobhunt: <words>`, exit 1). Changes to times go through `schedule.save_with_task`, so the task's triggers change first and `config.toml` only if that worked.
- Depends on: `settings`, `schedule`, `errors`, `paths`.
