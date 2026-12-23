"""Sleep's projector steps: which display it is, and the night view or a black window over it.

Part of SleepMode.sleep (control.machine). The projector counts as showing the night
sky only once a board page really shows it (is_showing); until then it's a black
window, waiting for the whiteboard. A daemon that's down is started here. The keeper's
night guard keeps repairing it (starting the daemon, or asking it to reopen its kiosk)
and uncovers the projector once the sky shows.
"""

import logging
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from signal_displays import Monitor

from sleepmode.control.deps import SleepDeps
from sleepmode.screens import BLACK_WINDOW, NIGHT_SKY, MonitorResult, split_projector
from sleepmode.whiteboard_link import WhiteboardUnavailableError, night_seed

log = logging.getLogger(__name__)

# Short: it's read out by voice. The keeper retries the night view (night_guard).
WAITING_FOR_WHITEBOARD = "waiting for the whiteboard; the night sky shows once it's up"


def split_for_sleep(
    recorded: Sequence[MonitorResult], monitors: Sequence[Monitor], name_match: str
) -> tuple[Monitor | None, list[Monitor]]:
    """The projector of this sleep and the other displays. The projector is picked once.

    Args:
        recorded: The results of the sleep this one updates; empty for a fresh sleep.
        monitors: Every listed display.
        name_match: The projector's name match, used only with nothing recorded.

    Returns:
        (projector or None, the rest). With something recorded it is the recorded one, or
        None if that isn't listed: a fresh pick could land on a monitor that is off. If
        only its device name or only its friendly name is still listed, the displays were
        renumbered (a restart mid-sleep), and it's picked afresh.
    """
    if not recorded:
        return split_projector(monitors, name_match)
    for was in (result for result in recorded if result.is_projector):
        for monitor in monitors:
            if (monitor.device_name, monitor.friendly_name) == (was.device_name, was.friendly_name):
                return monitor, [m for m in monitors if m is not monitor]
        if any(
            m.device_name == was.device_name or m.friendly_name == was.friendly_name
            for m in monitors
        ):
            return split_projector(monitors, name_match)
    return None, list(monitors)


def waiting_result(projector: Monitor) -> MonitorResult:
    """The projector under a black window, waiting for the whiteboard."""
    rect = (projector.x, projector.y, projector.width, projector.height)
    return MonitorResult(
        projector.device_name,
        projector.friendly_name,
        BLACK_WINDOW,
        WAITING_FOR_WHITEBOARD,
        rect,
        is_projector=True,
    )


def darken_projector(
    deps: SleepDeps, projector: Monitor, now: datetime
) -> tuple[MonitorResult, str | None]:
    """Ask the whiteboard for the night view; until a page shows it, a black window.

    Args:
        deps: Sleep's collaborators (whiteboard and start_whiteboard are used).
        projector: The projector's display.
        now: The current time (picks tonight's seed).

    Returns:
        The projector's result: NIGHT_SKY only if a page shows the night view now,
        else BLACK_WINDOW waiting for the whiteboard. Then a note if the whiteboard
        daemon couldn't be started. Never raises: a failed start is only that note.
    """
    note = None
    try:
        deps.whiteboard.show(night_seed(now))
        is_showing = deps.whiteboard.is_showing()
    except WhiteboardUnavailableError as error:
        log.warning("%s; covering the projector with a black window", error)
        is_showing, note = False, _start_whiteboard(deps)
    result = waiting_result(projector)
    if is_showing:
        result = replace(result, method=NIGHT_SKY, detail="")
    return result, note


def _start_whiteboard(deps: SleepDeps) -> str | None:
    """Start the whiteboard daemon if it's down; return a note if that failed."""
    try:
        deps.start_whiteboard()
    except OSError as error:
        log.warning("couldn't start the whiteboard daemon: %s", error)
        return f"Couldn't start the whiteboard: {error}"
    return None
