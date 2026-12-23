"""What is still usable in a damaged config.toml, so a save replaces only the bad values."""

from pathlib import Path

from jobhunt_tool.paths import CONFIG_PATH
from jobhunt_tool.settings.load import ConfigError, load_settings, parse_settings, read_toml
from jobhunt_tool.settings.model import DEFAULTS, Settings


def _good_keys(name: str, section: dict) -> dict:
    """The section's keys that parse together; a bad one is left to its default."""
    kept: dict = {}
    # Twice: a start after the default end only fits once its own end is kept.
    for key, value in [*section.items()] * 2:
        try:
            parse_settings({name: {**kept, key: value}})
        except ConfigError:
            continue
        kept[key] = value
    return kept


def load_repaired(path: Path = CONFIG_PATH) -> Settings:
    """`load_settings`, but a bad value or section costs only itself.

    A file that isn't parsable TOML gives DEFAULTS.
    """
    try:
        return load_settings(path)
    except ConfigError:
        pass  # go through it key by key below
    try:
        data = read_toml(path)
    except ConfigError:
        return DEFAULTS
    tables = {name: value for name, value in data.items() if isinstance(value, dict)}
    return parse_settings({name: _good_keys(name, table) for name, table in tables.items()})
