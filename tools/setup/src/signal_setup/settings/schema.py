"""A tool's settings schema: data/settings/<tool>.json.

{"files": [{"path", "example", "group"}], "settings": [{"key", "file", "type", "level",
"description", "hint", "rerun", "id", "min", "max", "required",
"choices", "choices_from", "empty_label", "unit", "recommended", "is_model", "allow_empty"}]}.
A file with an example is copied from it when missing; one without is a tracked file edited in
place. A setting's group is its file's group ("" for the tool's main settings step, e.g. "checker"
for an optional one; a group no step names, e.g. "models", is never prompted for or counted
as placeholders left). A `required` setting with no
value counts as a placeholder left. `id` defaults to `key` and must be unique in the tool. Defaults
come
from the example files. `is_model` marks a Claude model setting: it offers MODEL_CHOICES
unless it lists its own, and `recommended` (one of its choices) is the value the console
labels "(recommended)". `allow_empty` lets a str setting be set to nothing, which the tool reads
as "off" (every other str setting refuses an empty value).
"""

import json
import re
from dataclasses import dataclass, fields
from functools import cache
from importlib import resources

from signal_setup.settings.values import TYPES

LEVELS = ("basic", "advanced")
# The aliases a per-tool model setting offers; "default" names no model (Claude Code picks).
MODEL_CHOICES = (
    "default",
    "best",
    "fable",
    "opus",
    "sonnet",
    "haiku",
    "opus[1m]",
    "sonnet[1m]",
    "opusplan",
)


@dataclass(frozen=True)
class ConfigFile:
    """One config file a tool's settings live in (paths relative to the repo root)."""

    path: str
    example: str = ""
    group: str = ""


@dataclass(frozen=True)
class Setting:
    """One editable value: `key` in `file`, of `type`, shown with its description and hint."""

    id: str
    key: str
    file: str
    type: str = "str"
    level: str = "basic"
    description: str = ""
    hint: str = ""
    rerun: str = ""
    group: str = ""
    # Inclusive bounds for int and float settings (None: unbounded).
    min: float | None = None
    max: float | None = None
    # A fixed list the value must come from (a list setting: each item must).
    choices: tuple[str, ...] = ()
    # "<tool>/<source>": a live list the console reads from that tool's page provider. Setup
    # never runs it and doesn't check the value against it (the tool does).
    choices_from: str = ""
    # The label of the "" option in that live list (e.g. "none (signup tool off)").
    empty_label: str = ""
    # Shown after a number's box, e.g. "%", "minutes".
    unit: str = ""
    # The value the console labels "(recommended)"; must be one of the choices.
    recommended: str = ""
    # A Claude model setting: its choices default to MODEL_CHOICES.
    is_model: bool = False
    # An empty or missing value leaves the tool not set up.
    required: bool = False
    # A str setting that may be set to the empty string (the tool reads that as "off").
    allow_empty: bool = False


@dataclass(frozen=True)
class Schema:
    """A tool's config files and settings."""

    tool: str
    files: tuple[ConfigFile, ...]
    settings: tuple[Setting, ...]

    def files_in(self, group: str) -> tuple[ConfigFile, ...]:
        """The files of one group."""
        return tuple(f for f in self.files if f.group == group)

    def in_group(self, group: str) -> tuple[Setting, ...]:
        """The settings of one group."""
        return tuple(s for s in self.settings if s.group == group)


CHOICES_FROM = re.compile(r"^[a-z0-9-]+/[a-z0-9-]+$")


def _check_model_options(setting: Setting, bad: ValueError) -> None:
    """Raise `bad` when a model setting isn't a plain string drawn from MODEL_CHOICES (a
    subset is fine), or a recommended value isn't one of the choices."""
    if setting.is_model and (
        setting.type != "str"
        or setting.choices_from
        or not set(setting.choices) <= set(MODEL_CHOICES)
    ):
        raise bad
    if setting.recommended and setting.recommended not in setting.choices:
        raise bad


def _check_options(setting: Setting) -> None:
    """Raise ValueError when a setting's list or unit options don't fit its type."""
    bad = ValueError(f"bad choices, choices_from or unit in setting {setting.id!r}")
    _check_model_options(setting, bad)
    if setting.choices and (
        setting.type not in ("str", "list")
        or setting.choices_from
        or not all(isinstance(c, str) and c for c in setting.choices)
    ):
        raise bad
    if setting.choices_from and (
        setting.type != "str" or not CHOICES_FROM.match(setting.choices_from)
    ):
        raise bad
    if setting.empty_label and not setting.choices_from:
        raise bad
    if setting.unit and setting.type not in ("int", "float"):
        raise bad
    if setting.allow_empty and (setting.type != "str" or setting.choices or setting.required):
        raise bad


def _setting(raw: dict, groups: dict[str, str]) -> Setting:
    """A Setting from JSON; raises ValueError on a bad type, level, file or field."""
    names = {f.name for f in fields(Setting)}
    if set(raw) - names:
        raise ValueError(f"unknown setting fields {sorted(set(raw) - names)}")
    choices = tuple(raw.get("choices", ())) or (MODEL_CHOICES if raw.get("is_model") else ())
    setting = Setting(
        **{"id": raw["key"], **raw, "choices": choices, "group": groups.get(raw["file"], "")}
    )
    if setting.type not in TYPES or setting.level not in LEVELS or setting.file not in groups:
        raise ValueError(f"bad type, level or file in setting {setting.id!r}")
    _check_options(setting)
    return setting


@cache
def load(tool_id: str) -> Schema | None:
    """The tool's schema, or None when the tool has no settings."""
    path = resources.files("signal_setup").joinpath(f"data/settings/{tool_id}.json")
    if not path.is_file():
        return None
    raw = json.loads(path.read_text("utf-8"))
    files = tuple(ConfigFile(**f) for f in raw["files"])
    groups = {f.path: f.group for f in files}
    settings = tuple(_setting(s, groups) for s in raw["settings"])
    ids = [s.id for s in settings]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{tool_id}: duplicate setting ids")
    return Schema(tool_id, files, settings)
