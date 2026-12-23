"""Which of the owner's settings restrict a session, so a room session gets them too.

Follows the CLI's own idea of a restricting value (its `restrictive` table in 2.1.301, the last
version that shows it, checked against the settings schema of 2.1.354): for a switch only the value
that takes something away is carried, never the one that grants it. The README lists every setting
that is left behind and why. Those are also logged by name, so a restricting setting this module
doesn't know can't vanish silently.
"""

import functools
import logging
from typing import Any

logger = logging.getLogger(__name__)

# Carried only with one of these values.
_CARRIED_VALUES: dict[str, tuple[Any, ...]] = {
    "autoContinueAtUsageLimit": (False,),
    "autoUploadSessions": (False,),
    "crossSessionInbound": ("hold", "refuse"),
    "enforceAvailableModels": (True,),
    "feedbackDrafts": ("off",),
    "isolatePeerMachines": (True,),
    "modelProposedGoals": ("alwaysAsk", "disabled"),
    "remoteControlAtStartup": (False,),
    "syncClaudeAiPlugins": (False,),
    "syncClaudeAiSkills": (False,),
}
# Carried whatever they say. The cleanup periods aren't limits: the CLI deletes old transcripts
# by its default age when they're missing, the owner's own included.
_CARRIED_TYPES: dict[str, type] = {
    "allowedMcpServers": list,
    "availableModels": list,
    "cleanupPeriodDays": int,
    "deniedMcpServers": list,
    "desktopSessionCleanupPeriodDays": int,
    "disabledMcpjsonServers": list,
    "maxEffortLevel": str,
}
_PERMISSION_VALUES: dict[str, tuple[Any, ...]] = {
    "blockReadsOutsideWorkingDirectories": (True,),
    "blockWritesOutsideWorkingDirectories": (True,),
    "denyInsteadOfPrompting": (True,),
    "disableAutoMode": ("disable",),
}
# Handled by owner_settings.py. disableBypassPermissionsMode is always on for Signal's sessions.
_HANDLED = frozenset({"$schema", "permissions", "sandbox"})
_HANDLED_PERMISSIONS = frozenset({"deny", "ask", "disableBypassPermissionsMode"})
# Signal's own guards in a room session are hooks, so this one is never carried.
_NEVER = "disableAllHooks"


def restrictions(settings: dict[str, Any]) -> dict[str, Any]:
    """The top-level settings a room session gets, apart from permissions and sandbox.

    Raises:
        ValueError: One of them holds the wrong kind of value.
    """
    for name, kind in _CARRIED_TYPES.items():
        if name in settings and not isinstance(settings[name], kind):
            raise ValueError(f"{name} isn't a {kind.__name__}")
    carried = {name: value for name, value in settings.items() if _is_carried(name, value)}
    log_left_behind(tuple(sorted(settings.keys() - carried.keys() - _HANDLED)))
    return carried


def permission_restrictions(permissions: dict[str, Any]) -> dict[str, Any]:
    """The switches inside `permissions` a room session gets, next to the deny and ask rules."""
    carried = {
        name: value
        for name, value in permissions.items()
        if _is_one_of(value, _PERMISSION_VALUES.get(name, ()))
    }
    left = permissions.keys() - carried.keys() - _HANDLED_PERMISSIONS
    log_left_behind(tuple(sorted(f"permissions.{name}" for name in left)))
    return carried


def _is_carried(name: str, value: Any) -> bool:
    """Whether this value of a top-level setting restricts the session."""
    if name in _CARRIED_TYPES:
        return True
    if name in _CARRIED_VALUES:
        return _is_one_of(value, _CARRIED_VALUES[name])
    # As the CLI does, so off switches added in later versions are carried as well.
    if name.startswith("disable") and name != _NEVER:
        return _is_one_of(value, (True, "disable"))
    return name.startswith("enable") and value is False


def _is_one_of(value: Any, wanted: tuple[Any, ...]) -> bool:
    """Whether value is one of wanted, telling True from 1."""
    return any(type(value) is type(item) and value == item for item in wanted)


@functools.cache  # Once per set of names: the settings are read on every room turn.
def log_left_behind(names: tuple[str, ...]) -> None:
    """Log the settings a room session doesn't get."""
    if names:
        logger.warning("Room sessions don't get these Claude settings: %s", ", ".join(names))
