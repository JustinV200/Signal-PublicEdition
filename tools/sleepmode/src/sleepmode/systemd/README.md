# sleepmode.systemd

The Linux wake timer and keeper, as transient `systemd --user` units.

## Public API

- `SystemdWakeTimer(command, cwd)` meets `control.deps.Scheduler` with the timer `signal-sleepmode-wake`. A refused new time leaves no timer; the keeper still wakes at the wake time.
- `start_keeper_unit(options, startup_check_s) -> KeeperProcess` runs the keeper under `systemd-inhibit` in `signal-sleepmode-keeper-<session>`. Its `ExecStopPost` runs `sleepmode wake --reason keeper-died --session <id>`, which does nothing once that sleep is over. Raises `OSError` if it doesn't stay up.

## Depends on

`sleepmode.config`, `sleepmode.keeper` (the keeper's command), `sleepmode.schedule` (`ScheduleError`) and `sleepmode.shared.units` (the `systemctl` and `systemd-run` calls).
