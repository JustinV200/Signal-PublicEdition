"""start_keeper_unit: run the keeper as a systemd user unit, under a sleep inhibitor.

The Linux counterpart of sleepmode.keeper.start_keeper. The unit's ExecStopPost wakes
everything however the keeper ends (a crash, `kill -9`); it does nothing when that sleep
is already over.
"""

import logging
import sys
import time
from collections.abc import Callable

from sleepmode.config import TOOL_ROOT
from sleepmode.keeper import KeeperOptions, KeeperProcess, keeper_command, process_creation_time
from sleepmode.shared.units import RunCommand, run_command, run_systemctl, run_unit

log = logging.getLogger(__name__)

UNIT_PREFIX = "signal-sleepmode-keeper-"
_SESSION_CHARS = 12
# The ExecStopPost wake restores lights and screens, and may first wait for the state lock
# and then run slowly.
_STOP_TIMEOUT_S = 420
# `sleep` only: an `idle` inhibitor would also stop hypridle, and with it the screen lock.
_INHIBITOR = [
    "systemd-inhibit",
    "--what=sleep",
    "--who=Signal sleep mode",
    "--why=screens off, PC stays on",
    "--mode=block",
]


def start_keeper_unit(
    options: KeeperOptions,
    startup_check_s: float,
    run: RunCommand = run_command,
    sleep: Callable[[float], None] = time.sleep,
    python: str = sys.executable,
    started_at: Callable[[int], int] = process_creation_time,
) -> KeeperProcess:
    """Start the keeper unit and make sure it's still up startup_check_s later.

    Args:
        options: What the keeper does.
        startup_check_s: How long it must stay up to count as started.
        run, sleep, python, started_at: The systemd runner, clock, interpreter and
            process-start reader (tests pass fakes).

    Returns:
        The unit's main pid (the inhibitor, the keeper's parent) and its start time.

    Raises:
        OSError: It couldn't be started or didn't stay up. Any failure, Ctrl+C included,
            stops the unit before propagating.
    """
    unit = f"{UNIT_PREFIX}{options.session_id[:_SESSION_CHARS]}"
    wake = f'"{python}" -m sleepmode wake --reason keeper-died --session {options.session_id}'
    try:
        run_unit(
            unit,
            [*_INHIBITOR, *keeper_command(options, python)],
            cwd=TOOL_ROOT,
            properties=(f"TimeoutStopSec={_STOP_TIMEOUT_S}", f"ExecStopPost={wake}"),
            run=run,
        )
        sleep(startup_check_s)
        keeper = _main_process(unit, run, started_at)
    except BaseException:
        # Not waited for: stopping runs ExecStopPost, a whole wake.
        run_systemctl(["stop", "--no-block", f"{unit}.service"], run)
        raise
    log.info("keeper started (unit %s, pid %d)", unit, keeper.pid)
    return keeper


def _main_process(unit: str, run: RunCommand, started_at: Callable[[int], int]) -> KeeperProcess:
    """The running unit's main pid and start time.

    Raises:
        OSError: The unit isn't active.
    """
    completed = run_systemctl(
        ["show", f"{unit}.service", "-p", "ActiveState", "-p", "MainPID"], run
    )
    values = dict(line.split("=", 1) for line in completed.stdout.splitlines() if "=" in line)
    pid = int(values.get("MainPID") or 0)
    if values.get("ActiveState") != "active" or pid <= 0:
        raise OSError("the keeper exited straight away; see .state/sleepmode.log")
    return KeeperProcess(pid, started_at(pid))
