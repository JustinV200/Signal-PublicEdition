"""The nightly run."""

from signal_backup.run.commands import register
from signal_backup.run.deps import (
    RunDeps,
    configured_target,
    local_now,
    logged,
    open_restic,
    pick_target,
)
from signal_backup.run.job import RunOutcome, exit_code, run_backup
from signal_backup.run.lock import try_lock
from signal_backup.run.openkey import key_for

__all__ = [
    "RunDeps",
    "RunOutcome",
    "configured_target",
    "exit_code",
    "key_for",
    "local_now",
    "logged",
    "open_restic",
    "pick_target",
    "register",
    "run_backup",
    "try_lock",
]
