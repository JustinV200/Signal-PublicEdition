"""HyprScreens: turn outputs off and on through Hyprland's dpms (meets control.deps.Screens).

An output counts as off only when Hyprland then reports it off; otherwise it gets a black
window, like a monitor that refuses DDC/CI on Windows.
"""

import logging
import time
from collections.abc import Callable, Sequence

from signal_displays import Monitor

from sleepmode.hyprland.ctl import HyprlandError, eval_lua, lua_string, outputs_on
from sleepmode.hyprland.input_watch import WAKE_WORDS
from sleepmode.screens import BLACK_WINDOW, DPMS_OFF, MonitorResult

log = logging.getLogger(__name__)

# Also stops the input guard, so it can't fire after the wake, but tells its keeper first: a
# wake overlapping a newer sleep would otherwise leave that keeper up with no guard
# (input_watch.WAKE_SETTLE_S). No monitor in the dispatch means every output.
_WAKE_LUA = (
    f'if SIGNAL_SLEEP then hl.dispatch(hl.dsp.event("signal-sleep {WAKE_WORDS}")) '
    'SIGNAL_SLEEP.stop() end hl.dispatch(hl.dsp.dpms({ action = "enable" }))'
)


class HyprScreens:
    """Monitor power control through Hyprland."""

    def __init__(self, settle_s: float = 1.0, sleep: Callable[[float], None] = time.sleep) -> None:
        """Args: settle_s is the wait before checking the outputs; sleep is faked in tests."""
        self._settle_s = settle_s
        self._sleep = sleep

    def power_off(self, monitors: Sequence[Monitor]) -> list[MonitorResult]:
        """Turn each monitor off. Never raises.

        Returns:
            One result per monitor: DPMS_OFF (confirmed off), else BLACK_WINDOW and why.
        """
        errors = [self._try_off(monitor) for monitor in monitors]
        if any(error is None for error in errors):
            self._sleep(self._settle_s)
        try:
            states = outputs_on()
        except HyprlandError as error:
            states, errors = {}, [e or str(error) for e in errors]
        return [self._result(m, e, states) for m, e in zip(monitors, errors, strict=True)]

    def power_on(self, monitors: Sequence[Monitor]) -> dict[str, str]:
        """Turn every output on (the list only names who to report if it fails)."""
        try:
            eval_lua(_WAKE_LUA)
        except HyprlandError as error:
            log.warning("couldn't turn the screens on: %s", error)
            return {monitor.device_name: str(error) for monitor in monitors}
        return {}

    def _try_off(self, monitor: Monitor) -> str | None:
        """Ask for dpms off; the error text, or None if Hyprland accepted it."""
        name = lua_string(monitor.device_name)
        code = f'hl.dispatch(hl.dsp.dpms({{ action = "disable", monitor = {name} }}))'
        try:
            eval_lua(code)
        except HyprlandError as error:
            log.info("%s: no dpms off (%s); using a black window", monitor.device_name, error)
            return str(error)
        return None

    def _result(
        self, monitor: Monitor, error: str | None, states: dict[str, bool]
    ) -> MonitorResult:
        if error is None and states.get(monitor.device_name) is not False:
            error = "Hyprland doesn't report it off"
        method = DPMS_OFF if error is None else BLACK_WINDOW
        rect = (monitor.x, monitor.y, monitor.width, monitor.height)
        return MonitorResult(monitor.device_name, monitor.friendly_name, method, error or "", rect)
