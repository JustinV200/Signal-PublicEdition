"""Write one model setting the owner picked in Settings > Models.

The only writer of tools/console/.state/model-settings.json. Each field takes only the values
checked here; every other key in the file is kept. A file that can't be read as settings is
set aside under a dated name, never overwritten.
"""

import os
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_jsonstate import state_lock, write_json_atomic
from signal_modelchoice import MODEL_ALIASES

from signal_console.models.choices_reader import (
    MAX_CAP,
    MIN_CAP,
    NO_CAP,
    ROLES,
    STYLES,
    default_settings,
    load_file,
)

SWITCHABLE_SOURCES = ("claude", "codex", "local")
LOCAL_PREFIX = "local/"
MAX_MODEL_CHARS = len(LOCAL_PREFIX) + 512
# A Claude alias or full id.
CLAUDE_ID = re.compile(r"claude-[a-z0-9.\-]{1,60}(\[1m\])?")
# A local model's stored name: printable ASCII (llama.cpp's ids are file paths).
LOCAL_NAME = re.compile(r"local/[!-~]([ -~]*[!-~])?")
# Plain http to this PC with a port: the daemon's address rule, with the port required.
LOCAL_URL = re.compile(r"http://(127\.0\.0\.1|localhost|\[::1\]):([0-9]{1,5})(/v1)?/?")
MAX_PORT = 65535
UNREADABLE_SUFFIX = "unreadable"
# The role switches under "Abliterated models": who may use more than the reading tools.
ALLOWED_ROLES = ("main", "manager", "building", "reviewing")
LAST_SOURCE_WORDS = "It's the only source that's on, so it can't be turned off."


class ChoiceError(ValueError):
    """The request named no known field, or a value the field doesn't take."""


class ChoiceRefused(ValueError):  # noqa: N818 (names an outcome, as the route answers it)
    """A good value that can't be written now; str() is for the page."""


def write_choice(
    path: Path,
    field: object,
    value: object,
    *,
    lock: Path,
    clock: Callable[[], datetime] = datetime.now,
) -> None:
    """Set one field of the settings file.

    Args:
        path: The settings file.
        field: "style", "source.claude", "source.codex", "source.local", "usage_cap",
            "role.<job>", "trial.building", "local_url", "variant", "allow.main",
            "allow.manager", "allow.building", "allow.reviewing" or "allow.rooms" (from the
            request, unchecked).
        value: The new value (unchecked).
        lock: Held while the file is read and written.
        clock: Now, for a trial's `passed_on` and a set-aside file's name.

    Raises:
        ChoiceError: The field or value isn't allowed.
        ChoiceRefused: It would turn off the last source that's on, or the file can't be read.
        signal_jsonstate.StateFileError: The lock couldn't be taken or the file written.
    """
    update_choices(path, _change(field, value, clock), lock=lock, clock=clock)


def update_choices(
    path: Path,
    change: Callable[[dict], None],
    *,
    lock: Path,
    clock: Callable[[], datetime] = datetime.now,
) -> None:
    """Read the file under `lock`, apply `change` and write it whole (see write_choice).

    Raises:
        ChoiceRefused: The change refuses, or the file can't be read.
        signal_jsonstate.StateFileError: The lock couldn't be taken or the file written.
    """
    with state_lock(lock):
        data = _read_or_set_aside(path, clock)
        change(data)
        write_json_atomic(path, data)


def _change(field: object, value: object, clock: Callable[[], datetime]) -> Callable[[dict], None]:
    """The edit `field`/`value` asks for; checked before anything is read."""
    if field == "style":
        return _set(("style",), _checked(value in STYLES, value))
    if field in [f"source.{name}" for name in SWITCHABLE_SOURCES]:
        return _set_source(str(field).removeprefix("source."), _checked(type(value) is bool, value))
    if field == "usage_cap":
        is_percent = type(value) is int and MIN_CAP <= value <= MAX_CAP
        return _set(("usage_cap",), _checked(value is None or value == NO_CAP or is_percent, value))
    if field in [f"role.{job}" for job in ROLES]:
        is_allowed = value is None or is_model(value)
        return _set(("roles", str(field).removeprefix("role.")), _checked(is_allowed, value))
    if field == "trial.building":
        is_local = value is None or (is_model(value) and str(value).startswith(LOCAL_PREFIX))
        return _set_trial(_checked(is_local, value), clock)
    if field == "local_url":
        return _set(("local", "base_url"), _checked(_is_local_url(value), value))
    if field == "variant":
        return _set_variant(_checked(_is_variant(value), value))
    if field in [f"allow.{role}" for role in ALLOWED_ROLES]:
        role = str(field).removeprefix("allow.")
        return _set_allowed(role, _checked(type(value) is bool, value))
    if field == "allow.rooms":
        return _set(("abliterated", "rooms"), _checked(type(value) is bool, value))
    raise ChoiceError("there's no such setting")


def _checked(is_allowed: bool, value: Any) -> Any:
    if not is_allowed:
        raise ChoiceError("that value isn't allowed for this setting")
    return value


def is_model(value: object) -> bool:
    """Whether value is a model string a settings file may hold: Claude's or "local/<id>"."""
    if not isinstance(value, str) or len(value) > MAX_MODEL_CHARS:
        return False
    return (
        value in MODEL_ALIASES
        or CLAUDE_ID.fullmatch(value) is not None
        or LOCAL_NAME.fullmatch(value) is not None
    )


def is_local_model(value: object) -> bool:
    """Whether value is a "local/<id>" the settings file may hold."""
    return is_model(value) and str(value).startswith(LOCAL_PREFIX)


def _is_variant(value: object) -> bool:
    """{"normal": ref, "use": the abliterated ref or None}."""
    if not isinstance(value, dict) or set(value) != {"normal", "use"}:
        return False
    return is_local_model(value["normal"]) and (
        value["use"] is None or is_local_model(value["use"])
    )


def _set_variant(value: dict) -> Callable[[dict], None]:
    def change(data: dict) -> None:
        normal, use = value["normal"], value["use"]
        variant = table(table(data, "abliterated"), "variant")
        if use is None:
            variant.pop(normal, None)
            return
        pin = table(table(data, "abliterated"), "pins").get(use)
        if not isinstance(pin, dict) or pin.get("normal") != normal:
            raise ChoiceRefused("its file has to be pinned first")
        variant[normal] = use

    return change


def _set_allowed(role: str, is_allowed: bool) -> Callable[[dict], None]:
    def change(data: dict) -> None:
        settings = table(data, "abliterated")
        roles = settings.get("write_roles")
        others = [r for r in roles if r != role] if isinstance(roles, list) else []
        settings["write_roles"] = [*others, role] if is_allowed else others

    return change


def _is_local_url(value: object) -> bool:
    match = LOCAL_URL.fullmatch(value) if isinstance(value, str) else None
    return match is not None and 0 < int(match.group(2)) <= MAX_PORT


def _set(keys: tuple[str, ...], value: object) -> Callable[[dict], None]:
    def change(data: dict) -> None:
        for key in keys[:-1]:
            data = table(data, key)
        data[keys[-1]] = value

    return change


def _set_source(name: str, is_on: bool) -> Callable[[dict], None]:
    def change(data: dict) -> None:
        sources = table(data, "sources")
        others = [source for source, on in sources.items() if on is True and source != name]
        if not is_on and not others:
            raise ChoiceRefused(LAST_SOURCE_WORDS)
        sources[name] = is_on

    return change


def _set_trial(model: str | None, clock: Callable[[], datetime]) -> Callable[[dict], None]:
    def change(data: dict) -> None:
        trials = table(data, "trials")
        if model is None:
            trials.pop("building", None)
        else:
            trials["building"] = {"model": model, "passed_on": clock().date().isoformat()}

    return change


def table(data: dict, key: str) -> dict:
    """data[key] as a table, replacing anything else there."""
    if not isinstance(data.get(key), dict):
        data[key] = {}
    return data[key]


def _read_or_set_aside(path: Path, clock: Callable[[], datetime]) -> dict[str, Any]:
    """The file over the defaults, so what's written always has the whole shape."""
    try:
        found = load_file(path)
    except OSError as error:
        raise ChoiceRefused("the settings file is in use") from error
    except ValueError:
        stamp = clock().strftime("%Y-%m-%d-%H%M%S")
        aside = path.with_name(f"{path.stem}.{UNREADABLE_SUFFIX}-{stamp}{path.suffix}")
        try:
            os.replace(path, aside)
        except OSError as error:
            raise ChoiceRefused("the settings file is in use") from error
        found = None
    data = default_settings()
    for key, value in (found or {}).items():
        if isinstance(data.get(key), dict) and isinstance(value, dict):
            data[key] = data[key] | value
        else:
            data[key] = value
    return data
