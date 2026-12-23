"""Public API of sleepmode.hyprland: screens, input watch and projector cover on Hyprland."""

from sleepmode.hyprland.cover import HyprCover
from sleepmode.hyprland.ctl import HyprlandError, require_lua_hyprland
from sleepmode.hyprland.input_watch import HyprInputWatch
from sleepmode.hyprland.screens import HyprScreens

__all__ = [
    "HyprCover",
    "HyprInputWatch",
    "HyprScreens",
    "HyprlandError",
    "require_lua_hyprland",
]
