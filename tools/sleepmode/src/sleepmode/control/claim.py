"""What a sleep keeps from the one before it, and the state it saves before acting.

Pure functions for SleepMode.sleep (control.machine).
"""

import uuid
from dataclasses import replace
from datetime import datetime

from signal_displays import Monitor

from sleepmode.control.projector_step import waiting_result
from sleepmode.control.state import SleepState
from sleepmode.screens import DDC_OFF, DPMS_OFF, MonitorResult


def choose_wake_at(
    given: datetime | None, base: SleepState, is_update: bool, now: datetime
) -> datetime | None:
    """The given time, else the kept one: an update keeps it passed or not (the alarm
    then rings), an interrupted sleep's only while it's still ahead."""
    if given is not None:
        return given
    pending = base.wake_at
    if is_update or (pending is not None and pending > now):
        return pending
    return None


def claim_sleep(
    base: SleepState,
    projector: Monitor | None,
    wake_at: datetime | None,
    now: datetime,
    is_update: bool,
) -> SleepState:
    """What is saved before anything changes. An update keeps the session and keeper."""
    claim = replace(base, since=now, wake_at=wake_at, lights_off=True, notes=())
    # The projector is recorded from the start, so no wake ever powers it. No other
    # monitor is: a black-window one would open its window early.
    if projector is not None and not any(
        result.is_projector and result.device_name == projector.device_name
        for result in base.monitors
    ):
        others = (
            result
            for result in base.monitors
            if not result.is_projector and result.device_name != projector.device_name
        )
        claim = replace(claim, monitors=(*others, waiting_result(projector)))
    if is_update:
        return claim
    return replace(claim, session_id=uuid.uuid4().hex, keeper_pid=None, keeper_created=None)


def still_off(recorded: tuple[MonitorResult, ...], monitors: list[Monitor]) -> list[MonitorResult]:
    """The earlier sleep's results to keep: displays not listed now that are the projector
    or were off. Not black-window ones, whose old rect may lie on another display."""
    listed = {monitor.device_name for monitor in monitors}
    return [
        result
        for result in recorded
        if result.device_name not in listed
        and (result.is_projector or result.method in (DDC_OFF, DPMS_OFF))
    ]
