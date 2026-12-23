"""The lighting half of a wake: bring the lights back and save what that did.

Used by the wake (control/wake.py) after the awake state is saved, so slow lights never
hold the keeper's black windows up.
"""

import logging
from dataclasses import replace

from sleepmode.control.deps import SleepDeps
from sleepmode.control.state import SleepState, save_state

log = logging.getLogger(__name__)


def bring_lights_back(deps: SleepDeps, awake: SleepState, may_clear: bool) -> SleepState:
    """Restore the lights and save the result.

    Args:
        deps: Sleep mode's collaborators (lighting and state_path are used).
        awake: The awake state just saved.
        may_clear: Whether lights_off may be cleared: only by a wake that holds the lock.

    Returns:
        `awake` with the restore's lines and notes, and lights_off still set if the
        restore may work another time or may not be cleared. Never raises: a failed save
        is logged.
    """
    report = deps.lighting.restore()
    restored = replace(
        awake,
        lights_off=report.has_failed or not may_clear,
        lighting=awake.lighting + report.lines,
        notes=awake.notes + report.notes,
    )
    try:
        save_state(deps.state_path, restored)
    except OSError as error:
        log.warning("couldn't save the lighting restore: %s", error)
    return restored
