"""Public API of mail_tool.config: state paths, the owner's own address, and the optional
TOML settings (the send dialog and the attachment limits)."""

from mail_tool.config.owner_address import SET_COMMAND, load_owner_address, parse_owner_address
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
    "SET_COMMAND",
    "STATE_DIR",
    "TOOL_ROOT",
    "Settings",
    "UploadSettings",
    "load_owner_address",
    "load_settings",
    "parse_owner_address",
    "resolve_tool_path",
]
