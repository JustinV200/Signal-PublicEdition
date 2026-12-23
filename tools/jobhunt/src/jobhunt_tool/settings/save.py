"""Writes config.toml (atomically) and merges CLI changes into the current settings."""

import json
import os
from pathlib import Path

from jobhunt_tool.paths import CONFIG_PATH
from jobhunt_tool.settings.load import parse_settings
from jobhunt_tool.settings.model import Settings

_HEADER = (
    "# tools/jobhunt/config.toml: the job runner's settings (gitignored).\n"
    "# Written by the console's Job hunt page and the `jobhunt` CLI; hand edits are read,\n"
    "# but the next save rewrites this file without comments."
)
# Flat change name -> (section, key). Only these keys can be changed.
_KEYS = {
    "mode": ("schedule", "mode"),
    "times": ("schedule", "times"),
    "days": ("schedule", "days"),
    "every_hours": ("schedule", "every_hours"),
    "start": ("schedule", "start"),
    "end": ("schedule", "end"),
    "paused": ("pause", "paused"),
    "until": ("pause", "until"),
    "per_run": ("run", "per_run"),
    "search_rounds": ("run", "search_rounds"),
    "model": ("run", "model"),
    "locations": ("run", "locations"),
    "roles": ("run", "roles"),
    "field": ("run", "field"),
    "level": ("run", "level"),
    "sources": ("run", "sources"),
    "title_words": ("scan", "title_words"),
    "exclude_words": ("scan", "exclude_words"),
    "searches": ("scan", "searches"),
}


def _to_data(settings: Settings) -> dict:
    """Settings as the nested dict config.toml holds."""
    s, p, r, a = settings.schedule, settings.pause, settings.run, settings.applicant
    return {
        "schedule": {
            "mode": s.mode,
            "times": list(s.times),
            "days": list(s.days),
            "every_hours": s.every_hours,
            "start": s.start,
            "end": s.end,
        },
        "pause": {"paused": p.paused, "until": p.until.isoformat() if p.until else ""},
        "run": {
            "per_run": r.per_run,
            "search_rounds": r.search_rounds,
            "model": r.model,
            "locations": list(r.locations),
            "roles": list(r.roles),
            "field": r.field,
            "level": r.level,
            "sources": list(r.sources),
        },
        "scan": {
            "title_words": list(settings.scan.title_words),
            "exclude_words": list(settings.scan.exclude_words),
            "searches": list(settings.scan.searches),
        },
        # Not changeable through the CLI; written back so a save never drops it.
        "applicant": {"account_email": a.account_email, "base_resume": a.base_resume},
    }


def apply_changes(current: Settings, changes: dict) -> Settings:
    """Settings with only the given keys changed (a list value replaces the whole list).

    `changes` uses the flat names in _KEYS (`until` is "" or YYYY-MM-DD). Raises ConfigError
    when the result is invalid, and ValueError for an unknown key.
    """
    data = _to_data(current)
    for key, value in changes.items():
        if key not in _KEYS:
            raise ValueError(f"unknown setting '{key}'")
        section, name = _KEYS[key]
        data[section][name] = value
    return parse_settings(data)


def _toml_value(value: object) -> str:
    # json.dumps gives valid TOML for ints and basic strings. ensure_ascii=False: TOML rejects the
    # surrogate pairs json would write for characters like emoji.
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def save_settings(settings: Settings, path: Path = CONFIG_PATH) -> None:
    """Write the settings to `path` through a temp file and os.replace (no half-written file)."""
    lines = [_HEADER]
    for section, values in _to_data(settings).items():
        lines.append(f"\n[{section}]")
        lines.extend(f"{key} = {_toml_value(value)}" for key, value in values.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        os.replace(temp, path)
    except OSError:
        temp.unlink(missing_ok=True)  # a failed write must not leave config.toml.tmp behind
        raise
