"""The keeper's OS parts: keep-awake, black windows, input watch and message loop.

The one place in the keeper that picks Windows or Linux. run.py and night_guard.py import
these names from here, so the rest of the keeper is the same on both.
"""

import sys

if sys.platform == "win32":
    from sleepmode.keeper.awake import hold_awake, release_awake
    from sleepmode.keeper.blackout import BlackoutWindows
    from sleepmode.keeper.input_watch import InputWatch
    from sleepmode.keeper.message_loop import pump_messages, wait_for_messages
else:
    import time

    from sleepmode.hyprland import HyprCover as BlackoutWindows
    from sleepmode.hyprland import HyprInputWatch as InputWatch

    def hold_awake(keep_display_on: bool) -> None:
        """Nothing to do: the keeper's systemd unit holds the sleep inhibitor."""

    def release_awake() -> None:
        """Nothing to do: the inhibitor ends with the unit."""

    def pump_messages() -> None:
        """Nothing to pump: the input guard runs inside Hyprland and the covers are processes."""

    def wait_for_messages(timeout_s: float) -> None:
        """Sleep up to timeout_s; input is read off the event socket on the next pass."""
        time.sleep(timeout_s)


__all__ = [
    "BlackoutWindows",
    "InputWatch",
    "hold_awake",
    "pump_messages",
    "release_awake",
    "wait_for_messages",
]
