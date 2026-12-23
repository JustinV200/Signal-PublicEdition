"""Public API of audiohub.config: settings dataclasses, the TOML loader, and paths.

Every other audiohub package imports configuration from here only.
"""

from audiohub.config.loader import load_settings
from audiohub.config.paths import (
    CACHE_DIR,
    DEFAULT_CONFIG_PATH,
    MODELS_DIR,
    REPO_ROOT,
    TOOL_ROOT,
)
from audiohub.config.settings import (
    MUSIC_BACKENDS,
    AudioSettings,
    DuckingSettings,
    IpcSettings,
    KernelSettings,
    MusicSettings,
    PhoneSettings,
    Settings,
    SttSettings,
    TtsSettings,
    VadSettings,
    WakeSettings,
)
from audiohub.config.validation import ConfigError

__all__ = [
    "CACHE_DIR",
    "DEFAULT_CONFIG_PATH",
    "MODELS_DIR",
    "MUSIC_BACKENDS",
    "REPO_ROOT",
    "TOOL_ROOT",
    "AudioSettings",
    "ConfigError",
    "DuckingSettings",
    "IpcSettings",
    "KernelSettings",
    "MusicSettings",
    "PhoneSettings",
    "Settings",
    "SttSettings",
    "TtsSettings",
    "VadSettings",
    "WakeSettings",
    "load_settings",
]
