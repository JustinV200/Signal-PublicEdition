"""HyprInputWatch: the Linux InputWatch, fed by the Lua input guard running inside Hyprland.

The guard (input_guard.lua) turns the screens on by itself at the first real input and
sends a `custom>>signal-sleep input:` event, which this reads off Hyprland's event socket
so the keeper runs the full wake. A config reload drops the guard, so it's put back then.
"""

import logging
import socket
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from sleepmode.config import InputSettings
from sleepmode.hyprland.ctl import HyprlandError, eval_lua, event_socket, lua_string

log = logging.getLogger(__name__)

GUARD_FILE = Path(__file__).with_name("input_guard.lua")
# A deliberate move is measured by polling the pointer this often.
_POLL_MS = 100
_RECEIVE_BYTES = 4096
_INPUT_EVENT = "custom>>signal-sleep input: "
# Sent by a wake as it removes the guard (screens.py), in case this keeper is a newer
# sleep's and must finish that wake itself.
WAKE_WORDS = "input: a wake"
# A wake records "awake" only after its screen and whiteboard steps (5 s HTTP timeouts),
# and its own keeper exits on that. Waiting keeps that keeper from waking a second time.
WAKE_SETTLE_S = 10.0
_IGNORED_EVENT = "custom>>signal-sleep ignored "
_RELOAD_EVENT = "configreloaded>>"
# Keys that don't wake: media, volume, browser and launch keys, as evdev key codes.
IGNORED_EVDEV = (
    113, 114, 115, 140, 144, 150, 155, 156, 157, 158, 159, 163, 164, 165, 166, 167, 168,
    171, 172, 173, 200, 201, 207, 208, 209, 217, 224, 225, 226, 228, 229, 230, 248,
)  # fmt: skip
_XKB_OFFSET = 8  # the guard sees XKB key codes, which are the evdev codes plus 8


class HyprInputWatch:
    """Says whether there's been real input since the grace period ended."""

    def __init__(
        self,
        grace_s: float,
        mouse: InputSettings,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Connect to the event socket, then install the guard.

        Args:
            grace_s: Seconds from now during which input is ignored.
            mouse: Whether and how the mouse counts (sleepmode.toml's [input]).
            clock: Monotonic seconds; tests pass a fake.

        Raises:
            OSError: Hyprland can't be reached or refused the guard.
        """
        self._mouse = mouse
        self._clock = clock
        self._armed_at = clock() + grace_s
        self._buffer = b""
        self._has_input = False
        self._woken_until: float | None = None  # when another process's wake starts to count
        # Marks our guard, so closing doesn't remove the one a newer keeper installed.
        self._owner = uuid.uuid4().hex
        self._events: socket.socket = event_socket()  # first, so no event is missed
        try:
            self._install(grace_s)
        except OSError:
            self._events.close()
            raise

    def has_new_input(self) -> bool:
        """True once the guard has reported real input (and from then on).

        Raises:
            OSError: The event socket closed, or the guard couldn't be put back.
        """
        for line in self._read_lines():
            if line == f"custom>>signal-sleep {WAKE_WORDS}":
                log.info("a wake removed the input guard")
                if self._woken_until is None:
                    self._woken_until = self._clock() + WAKE_SETTLE_S
            elif line.startswith(_INPUT_EVENT):
                log.info("real input: %s", line.removeprefix(_INPUT_EVENT))
                self._has_input = True
            elif line.startswith(_IGNORED_EVENT):
                log.info("not waking: %s", line.removeprefix(_IGNORED_EVENT))
            elif line.startswith(_RELOAD_EVENT):
                log.info("Hyprland reloaded its config; putting the input guard back")
                self._install(max(0.0, self._armed_at - self._clock()))
        if self._woken_until is not None and self._clock() >= self._woken_until:
            self._has_input = True
        return self._has_input

    def close(self) -> None:
        """Remove the guard and close the socket. Never raises; safe to call twice."""
        is_ours = f"SIGNAL_SLEEP and SIGNAL_SLEEP.owner == {lua_string(self._owner)}"
        try:
            eval_lua(f"if {is_ours} then SIGNAL_SLEEP.stop() end")
        except HyprlandError as error:
            log.warning("couldn't remove the input guard: %s", error)
        self._events.close()

    def _read_lines(self) -> list[str]:
        """Every whole event line waiting on the socket; a partial one is kept for later."""
        while True:
            try:
                data = self._events.recv(_RECEIVE_BYTES)
            except BlockingIOError:
                break
            if not data:
                raise OSError("Hyprland's event socket closed")
            self._buffer += data
        *lines, self._buffer = self._buffer.split(b"\n")
        return [line.decode("utf-8", errors="replace") for line in lines]

    def _install(self, grace_s: float) -> None:
        ignored = ", ".join(f"[{code + _XKB_OFFSET}] = true" for code in IGNORED_EVDEV)
        # hl.timer refuses a timeout of 0.
        config = (
            f"{{ mouse = {str(self._mouse.mouse_wakes).lower()}, "
            f"px = {self._mouse.mouse_move_px:g}, "
            f"window_ms = {round(self._mouse.mouse_move_window_s * 1000)}, "
            f"poll_ms = {_POLL_MS}, grace_ms = {max(1, round(grace_s * 1000))}, "
            f"ignored = {{ {ignored} }} }}"
        )
        code = GUARD_FILE.read_text(encoding="utf-8").replace("@CFG@", config, 1)
        eval_lua(f"{code}\nSIGNAL_SLEEP.owner = {lua_string(self._owner)}")
