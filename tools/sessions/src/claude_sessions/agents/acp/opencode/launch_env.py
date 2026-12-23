"""launch_env: the environment of `opencode acp`, of its MCP servers and of its shell.

OpenCode gets an allowlist, never the daemon's whole environment, and every folder it
writes is moved into the agent's own. Its commands and MCP servers get the real folders
back, or uv and others would lose their caches. A private agent's temporary and config
folders are moved too, so what it writes goes when it does.
"""

import json
import os
import shlex
from collections.abc import Mapping
from pathlib import Path

from claude_sessions.processes import RUN_MARKER_ENV
from claude_sessions.roles import role_env

SHELL_NAME = "signal-shell"
_KEPT = ("PATH", "HOME", "LANG", "TERM", "TMPDIR", "USER", "SHELL", "SSH_AUTH_SOCK")
_KEPT_PREFIX = "LC_"
_DAEMON_PREFIX = "SESSIONS_"
_SESSION_ENV = {"SIGNAL_BRIEF_SURFACE": "managed"}
_MOVED = {"XDG_DATA_HOME": "data", "XDG_STATE_HOME": "state", "XDG_CACHE_HOME": "cache"}
# Moved as well for a private agent. Its commands keep the temporary one.
_MOVED_PRIVATE = {"XDG_CONFIG_HOME": "config-home", "TMPDIR": "tmp"}
PRIVATE_FOLDERS = tuple(_MOVED_PRIVATE.values())
_CONFIG_HOME = {"XDG_CONFIG_HOME": ".config"}
_DEFAULTS = {
    "XDG_DATA_HOME": ".local/share",
    "XDG_STATE_HOME": ".local/state",
    "XDG_CACHE_HOME": ".cache",
}
# What an MCP server needs to reach the desktop; the agent's shell doesn't get these.
_DESKTOP = ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "DISPLAY")
# Signal's own settings for OpenCode, which nothing it starts should see.
_HIDDEN = ("OPENCODE_CONFIG_CONTENT", "OPENCODE_CONFIG_DIR", "OPENCODE_DB")


def process_env(
    agent_dir: Path,
    role: str | None,
    agent_id: str,
    config: Mapping,
    environ: Mapping[str, str] = os.environ,
    *,
    is_private: bool = False,
) -> dict[str, str]:
    """OpenCode's whole environment, the run marker aside (the session adds it).

    Args:
        agent_dir: The agent's own folder.
        role: The agent's role.
        agent_id: The agent's id.
        config: config_for's result.
        environ: The daemon's environment.
        is_private: A private agent: temporary and config files stay in agent_dir too.
    """
    env = {
        key: value for key, value in environ.items() if key in _KEPT or key.startswith(_KEPT_PREFIX)
    }
    env |= {**role_env(role, agent_id), **_SESSION_ENV}
    moved = _MOVED | _MOVED_PRIVATE if is_private else _MOVED
    env |= {key: str(agent_dir / folder) for key, folder in moved.items()}
    return env | {
        "OPENCODE_CONFIG_CONTENT": json.dumps(config),
        "OPENCODE_CONFIG_DIR": str(agent_dir / "config"),
        "OPENCODE_DB": str(agent_dir / "opencode.db"),
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "OPENCODE_DISABLE_CLAUDE_CODE": "1",
        "OPENCODE_DISABLE_MODELS_FETCH": "1",
        "OPENCODE_DISABLE_AUTOUPDATE": "1",
    }


def mcp_env(environ: Mapping[str, str] = os.environ, *, is_private: bool = False) -> dict[str, str]:
    """What every MCP server's entry adds: the real data folders, the desktop, and the
    daemon's own SESSIONS_* overrides, so the sessions server reaches this daemon."""
    home = Path(environ.get("HOME") or Path.home())
    defaults = _DEFAULTS | _CONFIG_HOME if is_private else _DEFAULTS
    real = {key: environ.get(key) or str(home / rest) for key, rest in defaults.items()}
    passed = {key: value for key, value in environ.items() if key.startswith(_DAEMON_PREFIX)}
    return real | passed | {key: environ[key] for key in _DESKTOP if environ.get(key)}


def without_marker(command: str, args: list[str]) -> tuple[str, list[str]]:
    """An MCP server's command without the run marker and Signal's OpenCode settings.

    A daemon such a server starts (the whiteboard's) is shared by everyone: carrying the
    marker, closing this agent would kill it. The server itself ends when its input closes.
    """
    unset = [part for name in (RUN_MARKER_ENV, *_HIDDEN) for part in ("-u", name)]
    return "/usr/bin/env", [*unset, command, *args]


def write_shell(
    agent_dir: Path, environ: Mapping[str, str] = os.environ, *, is_private: bool = False
) -> Path:
    """Write the shell OpenCode runs commands with: bash, with the daemon's folders back.

    Returns:
        The script's path (mode 0700).
    """
    lines = ["#!/bin/bash"]
    for name in (*_MOVED, *(_CONFIG_HOME if is_private else ())):
        value = environ.get(name)
        lines.append(f"export {name}={shlex.quote(value)}" if value else f"unset {name}")
    # All of OpenCode's own, the server password among them, should it ever be there.
    lines += ['unset "${!OPENCODE_@}"', 'exec /bin/bash "$@"', ""]
    path = agent_dir / SHELL_NAME
    path.write_text("\n".join(lines), encoding="utf-8")
    path.chmod(0o700)
    return path
