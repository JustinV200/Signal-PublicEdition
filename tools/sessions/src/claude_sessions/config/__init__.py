"""Public API of claude_sessions.config: settings and the tool's fixed file locations."""

from claude_sessions.config.paths import (
    REPO_ROOT,
    TOOL_ROOT,
    agents_file,
    daemon_log_file,
    daemon_token_file,
    full_auto_file,
    local_agent_dir,
    local_agents_dir,
    private_file,
    read_only_file,
    sessions_file,
    throttled_mode_file,
)
from claude_sessions.config.settings import (
    DEFAULT_APPROVAL_TIMEOUT_S,
    DEFAULT_QUESTION_TIMEOUT_S,
    LOOPBACK_HOST,
    Settings,
    SettingsError,
    load_auto_close_hours,
    load_settings,
)

__all__ = [
    "DEFAULT_APPROVAL_TIMEOUT_S",
    "DEFAULT_QUESTION_TIMEOUT_S",
    "LOOPBACK_HOST",
    "REPO_ROOT",
    "TOOL_ROOT",
    "Settings",
    "agents_file",
    "local_agent_dir",
    "local_agents_dir",
    "private_file",
    "SettingsError",
    "daemon_log_file",
    "daemon_token_file",
    "full_auto_file",
    "load_auto_close_hours",
    "load_settings",
    "read_only_file",
    "sessions_file",
    "throttled_mode_file",
]
