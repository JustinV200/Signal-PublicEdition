"""Public API of rcs_tool.config: state paths and rcs.toml."""

from rcs_tool.config.constants import LOG_FORMAT, NO_WINDOW
from rcs_tool.config.engine_defaults import PINNED_GMCLI_SHA256, PINNED_GMCLI_VERSION
from rcs_tool.config.notify_settings import NotifySettings
from rcs_tool.config.paths import REPO_ROOT, TOOL_ROOT, StatePaths
from rcs_tool.config.send_settings import SendSettings
from rcs_tool.config.settings import (
    ConfigError,
    DaemonSettings,
    EngineSettings,
    OwnerSettings,
    RcsConfig,
    load_config,
)

__all__ = [
    "LOG_FORMAT",
    "NO_WINDOW",
    "PINNED_GMCLI_SHA256",
    "PINNED_GMCLI_VERSION",
    "REPO_ROOT",
    "TOOL_ROOT",
    "ConfigError",
    "DaemonSettings",
    "EngineSettings",
    "NotifySettings",
    "OwnerSettings",
    "RcsConfig",
    "SendSettings",
    "StatePaths",
    "load_config",
]
