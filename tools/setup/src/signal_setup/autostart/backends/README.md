# autostart/backends

The two backends of `setup autostart`'s Scheduler protocol, and the unit-file writer.

- `windows_tasks.py`: `WindowsScheduler`, Task Scheduler through PowerShell.
- `systemd_units.py`: `SystemdScheduler`, systemd user units through `systemctl --user`.
- `unit_files.py`: `UnitSpec`, `write_units` and `render_desktop`, which write the unit files.

Public API (from `__init__.py`): `WindowsScheduler`, `SystemdScheduler`, `UnitSpec`, `write_units`,
`render_desktop`, `DEFAULT_UNIT_DIR`.

Depends on `autostart.scheduler` (`TaskState`, `AutostartRefused`) and `autostart.when`.
