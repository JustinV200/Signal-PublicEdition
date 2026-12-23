"""The owner's model settings: style, sources, usage cap, picks and trials.

The console writes tools/console/.state/model-settings.json in the main checkout and the
daemon reads it at every use. A missing file means the defaults (Claude only, Balanced,
no trials), and so does an unreadable one; one bad field falls back by itself.
"""

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# The ceiling's own retry: Windows refuses a read while the console's replace is in flight.
# A private name, imported on purpose: model_ceiling.py is copied byte for byte across tools, so
# it can't be changed to publish it.
from claude_sessions.models.abliterated import AbliteratedSettings, parse_abliterated
from claude_sessions.models.model_ceiling import _read_bytes, main_checkout
from claude_sessions.models.ref import ModelRefused, Source, parse_ref

logger = logging.getLogger(__name__)

CHOICES_PARTS = ("tools", "console", ".state", "model-settings.json")
_MAIN = main_checkout(Path(__file__).resolve())
CHOICES_FILE = _MAIN.joinpath(*CHOICES_PARTS) if _MAIN else None
VERSION = 1
STYLES = ("best", "balanced", "saver")
ROLES = ("orchestration", "planning", "building", "reviewing", "design")
NO_CAP = "none"
MIN_CAP, MAX_CAP = 1, 100
DEFAULT_LOCAL_URL = "http://127.0.0.1:11434"


@dataclass(frozen=True)
class Trial:
    """A role's passed trial: it holds for this exact model only."""

    model: str
    passed_on: str


@dataclass(frozen=True)
class LocalSettings:
    """Where the local model server listens (checked by whoever connects to it)."""

    base_url: str = DEFAULT_LOCAL_URL


def _default_sources() -> dict[Source, bool]:
    return {source: source is Source.CLAUDE for source in Source}


@dataclass(frozen=True)
class ModelChoices:
    """The settings file's contents; the defaults are what a missing file means.

    Attributes:
        style: One of STYLES.
        sources: Whether each source is on.
        usage_cap: None (the default limits), a percent from 1 to 100, or "none".
        roles: The owner's pick per role in ROLES; None lets Signal decide.
        trials: The passed trials by role; a role without one is absent.
        local: The local server.
        abliterated: Pins, the version switch and what such a model may do.
    """

    style: str = "balanced"
    sources: Mapping[Source, bool] = field(default_factory=_default_sources)
    usage_cap: float | str | None = None
    roles: Mapping[str, str | None] = field(default_factory=lambda: dict.fromkeys(ROLES))
    trials: Mapping[str, Trial] = field(default_factory=dict)
    local: LocalSettings = field(default_factory=LocalSettings)
    abliterated: AbliteratedSettings = field(default_factory=AbliteratedSettings)


def load_choices(path: Path | None = None) -> ModelChoices:
    """Read the settings file; never raises (see the module doc for bad files)."""
    path = path or CHOICES_FILE  # looked up per call so tests can point it at a tmp file
    if path is None:
        return ModelChoices()
    try:
        data = json.loads(_read_bytes(path))
    except FileNotFoundError:
        return ModelChoices()
    except (OSError, ValueError, RecursionError) as error:
        logger.warning("%s: can't read it (%s); using Claude only", path.name, error)
        return ModelChoices()
    if not isinstance(data, dict) or data.get("version") != VERSION:
        logger.warning("%s: not a version %d settings file; using Claude only", path.name, VERSION)
        return ModelChoices()
    return _choices(data)


def _choices(data: dict) -> ModelChoices:
    default = ModelChoices()
    abliterated = parse_abliterated(data.get("abliterated"))
    sources = _sources(data)
    if abliterated.is_broken:
        sources[Source.LOCAL] = False  # The marks are lost, so no local model is trusted.
    return ModelChoices(
        style=_value(data, "style", lambda v: v in STYLES, default.style),
        sources=sources,
        usage_cap=_value(data, "usage_cap", _is_cap, default.usage_cap),
        roles=_picks(_table(data, "roles")),
        trials=_trials(_table(data, "trials")),
        local=LocalSettings(
            _value(_table(data, "local"), "base_url", _is_text, default.local.base_url)
        ),
        abliterated=abliterated,
    )


def _value(table: Mapping, key: str, is_valid: Callable[[Any], bool], default: Any) -> Any:
    """table[key] when valid, else `default` with a warning (none when absent)."""
    if key not in table:
        return default
    if is_valid(table[key]):
        return table[key]
    logger.warning("model settings: %s isn't usable; using the default", key)
    return default


def _table(data: dict, key: str) -> dict:
    return _value(data, key, lambda v: isinstance(v, dict), {})


def _sources(data: dict) -> dict[Source, bool]:
    """A bad value counts as off, except Claude, which stays on."""
    table = _table(data, "sources")
    return {
        source: _value(table, source.value, lambda v: isinstance(v, bool), source is Source.CLAUDE)
        for source in Source
    }


def _picks(table: dict) -> dict[str, str | None]:
    """Each role's pick as records store a model, so no reader sees what was typed."""
    picks = {role: _value(table, role, _is_pick, None) for role in ROLES}
    return {role: pick and parse_ref(pick).stored for role, pick in picks.items()}


def _trials(table: dict) -> dict[str, Trial]:
    trials = {}
    for role in ROLES:
        entry = _value(table, role, _is_trial, None)
        if entry is not None:
            trials[role] = Trial(parse_ref(entry["model"]).stored, entry["passed_on"])
    return trials


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_cap(value: Any) -> bool:
    if value is None or value == NO_CAP:
        return True
    return type(value) in (int, float) and MIN_CAP <= value <= MAX_CAP


def _is_pick(value: Any) -> bool:
    if value is None:
        return True
    if not _is_text(value):
        return False
    try:
        parse_ref(value)
    except ModelRefused:
        return False
    return True


def _is_trial(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    is_filled = all(_is_text(value.get(k)) for k in ("model", "passed_on"))
    return is_filled and _is_pick(value["model"])


def has_other_sources() -> bool:
    """Whether a source besides Claude is on. With none, agents are told and offered nothing
    about Signal's helpers."""
    return any(is_on for source, is_on in load_choices().sources.items() if source != Source.CLAUDE)
