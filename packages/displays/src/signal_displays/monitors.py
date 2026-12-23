"""List the attached monitors and pick the projector, on Windows or Hyprland.

Lifted from tools/whiteboard so other tools find the projector the same way.
The enumeration itself is platform specific (windows.py, hyprland.py) and imported
only when used. The board's "projector pixels" are the logical size, physical /
scale: a 1920x1080 projector at 150% is a 1280x720 CSS-pixel page.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

log = logging.getLogger(__name__)


class ProjectorNotFoundError(LookupError):
    """Raised when no monitor matches the configured name and there's no non-primary display."""


@dataclass(frozen=True)
class Monitor:
    """One display: its OS name, EDID friendly name, physical bounds and scale.

    `device_name` is `\\\\.\\DISPLAYn` on Windows and the Hyprland output name (`DP-1`)
    on Linux. `x` and `y` are physical desktop pixels on Windows and Hyprland layout
    coordinates on Linux. `handle` is the Windows HMONITOR from enumeration (0 on Linux,
    or when built by hand). It is only valid until the display layout changes, so use it
    right after list_monitors.
    """

    device_name: str
    friendly_name: str
    x: int
    y: int
    width: int
    height: int
    is_primary: bool
    scale: float = 1.0
    handle: int = 0

    @property
    def logical_size(self) -> tuple[int, int]:
        """(width, height) in logical pixels, i.e. CSS pixels of a fullscreen page on it."""
        return round(self.width / self.scale), round(self.height / self.scale)


def list_monitors() -> list[Monitor]:
    """List every attached monitor with its physical-pixel size.

    Friendly names are best-effort on Windows: if the display-config API fails, they're
    empty strings and a warning is logged.

    Raises:
        OSError: If enumeration fails (on Linux: no Hyprland session, or no hyprctl).
    """
    # Imported here so the other platform's module (and its calls) never loads.
    if sys.platform == "win32":
        from signal_displays.windows import list_windows_monitors

        return list_windows_monitors()
    from signal_displays.hyprland import list_hyprland_monitors

    return list_hyprland_monitors()


def pick_projector(monitors: list[Monitor], name_match: str) -> Monitor:
    """Choose the projector: a case-insensitive name match, else the first non-primary display.

    Args:
        monitors: From list_monitors.
        name_match: Substring of the friendly name or the device name; "" skips matching.

    Raises:
        ProjectorNotFoundError: If nothing matches and every display is primary.
    """
    needle = name_match.lower()
    if needle:
        for monitor in monitors:
            if needle in monitor.friendly_name.lower() or needle in monitor.device_name.lower():
                return monitor
    for monitor in monitors:
        if not monitor.is_primary:
            log.info("no monitor matches %r; using non-primary %s", name_match, monitor.device_name)
            return monitor
    raise ProjectorNotFoundError(
        f"no projector found: nothing matches {name_match!r} and there is no second display. "
        "Is the projector on and set to extend the desktop?"
    )


def find_projector(name_match: str) -> Monitor:
    """Find the projector on this machine (list_monitors + pick_projector).

    Raises:
        ProjectorNotFoundError: If there is no matching or non-primary display.
        OSError: If monitor enumeration fails.
    """
    return pick_projector(list_monitors(), name_match)
