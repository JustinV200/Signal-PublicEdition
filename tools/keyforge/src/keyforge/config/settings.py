"""Reads .state/keyforge.toml: model and adapter folders, and layers typing may ignore.

The file is optional. Without it, or without a key, the defaults point at the user's data
folder (%LOCALAPPDATA%\\keyforge on Windows, ~/.local/share/keyforge on Linux), the same
paths keyforge.example.toml shows. Relative paths resolve against tools/keyforge. The
trained model comes from `keyforge model download`, or put your own there.
"""

import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from keyforge.config.paths import CONFIG_FILE, TOOL_ROOT

# The checkpoint and standardization stats the training pipeline writes.
CHECKPOINT_NAME = "best_model.pt"
STATS_NAME = "cont_stats.json"


def _default_home() -> Path:
    """The user's data folder for KeyForge: where the model and the adapters go by default."""
    if sys.platform == "linux":
        return Path.home() / ".local" / "share" / "keyforge"
    local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(local) / "keyforge"


_DEFAULT_HOME = _default_home()
DEFAULT_MODEL_DIR = _DEFAULT_HOME / "Model"
# Per-user personalization adapters: <users dir>/<name>/adapter.pt
DEFAULT_USERS_DIR = _DEFAULT_HOME / "users"

# Linux: the layer-shell namespaces that never take the keyboard, so typing goes on with
# them open: Waybar, mako's and dunst's popups, and swaync's popup (not its control
# centre). Never add a launcher, a menu or a lock screen.
DEFAULT_PASSIVE_LAYERS = ("waybar", "notifications", "swaync-notification-window")

_KEYS = {"model_dir", "users_dir", "passive_layers"}


class ConfigError(ValueError):
    """keyforge.toml can't be read or doesn't fit the expected shape."""


class ModelFilesMissing(FileNotFoundError):
    """best_model.pt or cont_stats.json isn't in the configured model folder."""


@dataclass(frozen=True)
class Settings:
    """Resolved KeyForge settings.

    Attributes:
        model_dir: Folder holding best_model.pt and cont_stats.json.
        users_dir: Folder of per-user adapters (<name>/adapter.pt); may not exist.
        passive_layers: Wayland layer namespaces that may stay open while typing.
    """

    model_dir: Path = DEFAULT_MODEL_DIR
    users_dir: Path = DEFAULT_USERS_DIR
    passive_layers: tuple[str, ...] = DEFAULT_PASSIVE_LAYERS

    @property
    def checkpoint_path(self) -> Path:
        """The trained checkpoint, best_model.pt."""
        return self.model_dir / CHECKPOINT_NAME

    @property
    def stats_path(self) -> Path:
        """The standardization stats, cont_stats.json."""
        return self.model_dir / STATS_NAME

    def require_model_files(self) -> None:
        """Check both model files exist before the slow model load starts.

        Raises:
            ModelFilesMissing: One-line message naming the missing file and where to put it.
        """
        for path in (self.checkpoint_path, self.stats_path):
            if not path.is_file():
                raise ModelFilesMissing(
                    f"{path.name} not found. Run `uv run --project tools/keyforge keyforge model "
                    f"download` to get the trained model, or put your own {CHECKPOINT_NAME} "
                    f"and {STATS_NAME} in "
                    f"{self.model_dir} (or set model_dir in {CONFIG_FILE})"
                )


def load_settings(path: Path = CONFIG_FILE) -> Settings:
    """Read keyforge.toml.

    Args:
        path: The config file; a missing file means every default.

    Returns:
        The settings, with paths resolved against tools/keyforge.

    Raises:
        ConfigError: The file can't be parsed, has an unknown key, or a value has the wrong type.
    """
    data = _read(path)
    unknown = set(data) - _KEYS
    if unknown:
        raise ConfigError(f"{path.name}: unknown key(s) {sorted(unknown)}")
    defaults = Settings()
    return Settings(
        model_dir=_path_value(data, "model_dir", defaults.model_dir, path.name),
        users_dir=_path_value(data, "users_dir", defaults.users_dir, path.name),
        passive_layers=_names_value(data, "passive_layers", defaults.passive_layers, path.name),
    )


def _read(path: Path) -> dict[str, Any]:
    """The file's top-level table; {} when the file is missing."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"can't read {path.name}: {error}") from error


def _path_value(data: dict[str, Any], key: str, default: Path, name: str) -> Path:
    """data[key] as a path resolved against tools/keyforge, or the default when absent."""
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{name}: {key} must be a non-empty path string")
    return TOOL_ROOT / Path(value)


def _names_value(
    data: dict[str, Any], key: str, default: tuple[str, ...], name: str
) -> tuple[str, ...]:
    """data[key] as a list of names, or the default when absent."""
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ConfigError(f"{name}: {key} must be a list of non-empty strings")
    return tuple(value)
