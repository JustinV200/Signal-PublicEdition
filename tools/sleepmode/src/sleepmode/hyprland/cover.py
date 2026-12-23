"""HyprCover: black windows over outputs on Linux (the same shape as BlackoutWindows).

Each cover is a small tkinter process (cover_window) that a Hyprland window rule puts on
one output, filling it. A process, not a window in the keeper: an X client that hangs
mustn't stall the keeper. A failure is logged, never raised: a lit projector mustn't end
the sleep.
"""

import logging
import subprocess
import sys
from collections.abc import Sequence

from signal_displays import list_monitors

from sleepmode.hyprland.ctl import HyprlandError, eval_lua, lua_string

log = logging.getLogger(__name__)

CLASS_PREFIX = "signal-sleepmode-cover-"
_EXIT_WAIT_S = 5.0


class HyprCover:
    """The keeper's black windows, one per rect."""

    def __init__(self, rects: Sequence[tuple[int, int, int, int]]) -> None:
        """Cover the output at each rect (x, y, width, height, as list_monitors reports it)."""
        self._processes: list[subprocess.Popen[bytes]] = []
        if not rects:
            return
        try:
            outputs = {(m.x, m.y, m.width, m.height): m.device_name for m in list_monitors()}
        except OSError as error:
            log.warning("can't list the displays to cover them: %s", error)
            return
        for rect in rects:
            output = outputs.get(rect)
            if output is None:
                log.warning("no display at %s to cover", rect)
                continue
            self._cover(output)

    def close(self) -> None:
        """End every cover process. Safe to call twice."""
        for process in self._processes:
            process.kill()
            try:
                process.wait(timeout=_EXIT_WAIT_S)
            except subprocess.TimeoutExpired:
                log.warning("the cover process %d didn't exit", process.pid)
        self._processes.clear()

    def _cover(self, output: str) -> None:
        # Lower case: Tk capitalises the class's first letter and lower-cases the rest.
        class_name = f"{CLASS_PREFIX}{output.lower()}"
        try:
            eval_lua(_window_rule(class_name, output))
            self._processes.append(
                subprocess.Popen(
                    [sys.executable, "-m", "sleepmode.hyprland.cover_window", class_name],
                    stdin=subprocess.DEVNULL,
                )
            )
        except (HyprlandError, OSError) as error:
            log.warning("couldn't cover %s: %s", output, error)


def _window_rule(class_name: str, output: str) -> str:
    """The Hyprland rule that puts the cover's window over `output`, without taking focus."""
    match = lua_string(f"^[Ss]{class_name[1:]}$")
    return (
        f"hl.window_rule({{ name = {lua_string(class_name)}, match = {{ class = {match} }}, "
        f"monitor = {lua_string(output)}, float = true, pin = true, no_initial_focus = true, "
        "border_size = 0, rounding = 0, no_shadow = true, no_anim = true, "
        'size = "monitor_w monitor_h", move = "0 0" })'
    )
