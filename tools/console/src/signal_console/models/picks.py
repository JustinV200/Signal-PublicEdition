"""Apply one model or effort pick from the console: an index into a fixed list, never a string.

Orchestrator picks go into .claude/settings.local.json (settings_writer), so
they reach every new Signal session; each of its lists starts with
USE_USER_SETTINGS, which removes the key. The `agents` target's `ceiling` pick goes
into model-ceiling.json (ceiling_writer); its list starts with NO_LIMIT.
"""

from typing import Literal

from signal_jsonstate import state_lock
from signal_modelchoice import EFFORT_LEVELS, MODEL_ALIASES

from signal_console.models.ceiling_writer import write_ceiling
from signal_console.models.files import ModelFiles
from signal_console.models.model_ceiling import TIERS
from signal_console.models.settings_writer import SettingsFiles, write_local_setting

Target = Literal["orchestrator", "agents"]
Field = Literal["model", "effort", "ceiling"]
# Which fields each target takes.
TARGET_FIELDS: dict[Target, tuple[Field, ...]] = {
    "orchestrator": ("model", "effort"),
    "agents": ("ceiling",),
}
TARGETS: tuple[Target, ...] = tuple(TARGET_FIELDS)

# The orchestrator lists' first entry: unset the key, so the user settings decide.
USE_USER_SETTINGS = None
SETTINGS_KEYS: dict[Field, str] = {"model": "model", "effort": "effortLevel"}
# The ceiling list's first entry: no limit.
NO_LIMIT = None
CEILING_CHOICES = tuple(TIERS)  # haiku, sonnet, opus, fable: lowest first


class PickError(ValueError):
    """The request named no known target or field, or an index outside its list."""


def pick_options(target: Target, field: Field) -> tuple[str | None, ...]:
    """The list a pick for `target`'s `field` indexes into (None = use my user settings)."""
    if field == "ceiling":
        return (NO_LIMIT, *CEILING_CHOICES)
    values = MODEL_ALIASES if field == "model" else EFFORT_LEVELS
    return (USE_USER_SETTINGS, *values)


def apply_pick(files: ModelFiles, target: object, field: object, index: object) -> None:
    """Write the pick at `index` of pick_options(target, field).

    Args:
        files: Where the settings, backup and lock live.
        target: "orchestrator" or "agents" (from the request, unchecked).
        field: "model" or "effort" for the orchestrator, "ceiling" for agents (unchecked).
        index: The position in that list (unchecked).

    Raises:
        PickError: The target, field or index isn't valid.
        SettingsWriteError: The settings file refused the write (see settings_writer).
        signal_jsonstate.StateFileError: The lock couldn't be taken or the file written.
    """
    checked_target = _member(target, TARGETS, "target")
    checked_field = _member(field, TARGET_FIELDS[checked_target], "field")
    options = pick_options(checked_target, checked_field)
    # bool is an int subclass, and True isn't a position.
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(options):
        raise PickError(f"index must be 0 to {len(options) - 1}")
    value = options[index]
    with state_lock(files.lock):
        if checked_target == "agents":
            write_ceiling(files.ceiling, value)
            return
        settings = SettingsFiles(files.settings, files.backup)
        write_local_setting(settings, SETTINGS_KEYS[checked_field], value)


def _member[T](value: object, allowed: tuple[T, ...], what: str) -> T:
    # Returns the list's own item, so the result carries its Literal type.
    for item in allowed:
        if item == value:
            return item
    raise PickError(f"{what} must be one of {allowed}")
