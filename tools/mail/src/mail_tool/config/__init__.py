"""Public API of mail_tool.config: state paths and the optional TOML settings
(the send dialog and the attachment limits)."""

from mail_tool.config.paths import (
    ACCOUNTS_DIR,
    CLIENT_SECRETS_PATH,
    CONFIG_PATH,
    REPO_ROOT,
    STATE_DIR,
    TOOL_ROOT,
    resolve_tool_path,
)
from mail_tool.config.settings import DownloadSettings, Settings, UploadSettings, load_settings

__all__ = [
    "ACCOUNTS_DIR",
    "CLIENT_SECRETS_PATH",
    "CONFIG_PATH",
    "DownloadSettings",
    "REPO_ROOT",
    "STATE_DIR",
    "TOOL_ROOT",
    "Settings",
    "UploadSettings",
    "load_settings",
    "resolve_tool_path",
]
