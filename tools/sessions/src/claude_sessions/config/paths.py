"""Fixed filesystem locations for the sessions tool: its root, its state folder and the files in it.

The state folder (`tools/sessions/.state/`, gitignored) holds the daemon's
agent records (`agents.json`; `sessions.json` is their old name, migrated on
start), the local full-auto switch (`full-auto.json`), throttled mode
(`throttled-mode.json`), the owner's list of read-only commands
(`read-only-commands.json`), its IPC token and the background daemon's log.
Settings may point it elsewhere (tests do), so everything else takes the
folder as a parameter. The voice hub's token is written by tools/audiohub.
"""

from pathlib import Path

# src/claude_sessions/config/paths.py -> parents: config, claude_sessions, src, tools/sessions.
TOOL_ROOT = Path(__file__).resolve().parents[3]
# tools/sessions -> tools -> the Signal repo root.
REPO_ROOT = TOOL_ROOT.parents[1]

DEFAULT_STATE_DIR = TOOL_ROOT / ".state"
# Optional per-machine settings file (see sessions.example.toml); missing means defaults.
CONFIG_FILE_NAME = "sessions.toml"
DEFAULT_CONFIG_FILE = TOOL_ROOT / CONFIG_FILE_NAME
# audiohub writes its kernel's IPC token here each time the hub starts.
DEFAULT_HUB_TOKEN_FILE = REPO_ROOT / "tools" / "audiohub" / ".cache" / "ipc-token"

AGENTS_FILE_NAME = "agents.json"
# The agent records' old name; the daemon migrates it to AGENTS_FILE_NAME on start.
SESSIONS_FILE_NAME = "sessions.json"
FULL_AUTO_FILE_NAME = "full-auto.json"
THROTTLED_MODE_FILE_NAME = "throttled-mode.json"
DAEMON_LOG_FILE_NAME = "daemon.log"
DAEMON_TOKEN_FILE_NAME = "token"
# Lives here, not in settings.py, because the token file name depends on it.
DEFAULT_DAEMON_PORT = 8766


LOCAL_AGENTS_DIR_NAME = "local-agents"


def local_agents_dir(state_dir: Path) -> Path:
    """The folder holding each local agent's own folder (its conversation and config)."""
    return state_dir / LOCAL_AGENTS_DIR_NAME


def local_agent_dir(state_dir: Path, agent_id: str) -> Path:
    """One local agent's folder.

    Raises:
        ValueError: agent_id could point anywhere else.
    """
    if not agent_id or Path(agent_id).name != agent_id or agent_id in (".", ".."):
        raise ValueError(f"Agent id {agent_id!r} can't name a folder.")
    return local_agents_dir(state_dir) / agent_id


def agents_file(state_dir: Path) -> Path:
    """Where the daemon persists its agent records (spec 9).

    Args:
        state_dir: The tool's state folder.

    Returns:
        The path of `agents.json` inside it.
    """
    return state_dir / AGENTS_FILE_NAME


def private_file(state_dir: Path) -> Path:
    """Where private agents' records go; never in agents.json (daemon.private)."""
    return state_dir / "private-agents.json"


def sessions_file(state_dir: Path) -> Path:
    """Where older daemons kept the agent records; read once to migrate them.

    Args:
        state_dir: The tool's state folder.

    Returns:
        The path of `sessions.json` inside it.
    """
    return state_dir / SESSIONS_FILE_NAME


def full_auto_file(state_dir: Path) -> Path:
    """Where the daemon keeps the local full-auto switch (spec 7.4, plan D6).

    Args:
        state_dir: The tool's state folder.

    Returns:
        The path of `full-auto.json` inside it.
    """
    return state_dir / FULL_AUTO_FILE_NAME


def throttled_mode_file(state_dir: Path) -> Path:
    """Where the daemon keeps throttled mode (daemon.throttled_mode).

    Args:
        state_dir: The tool's state folder.

    Returns:
        The path of `throttled-mode.json` inside it.
    """
    return state_dir / THROTTLED_MODE_FILE_NAME


def read_only_file(state_dir: Path) -> Path:
    """Where the owner's list of read-only commands is kept (read_only.ListedCommands).

    Args:
        state_dir: The tool's state folder.

    Returns:
        The path of `read-only-commands.json` inside it.
    """
    return state_dir / "read-only-commands.json"


def daemon_log_file(state_dir: Path) -> Path:
    """Where a daemon started in the background writes its stdout and stderr.

    Args:
        state_dir: The tool's state folder.

    Returns:
        The path of `daemon.log` inside it.
    """
    return state_dir / DAEMON_LOG_FILE_NAME


def daemon_token_file(state_dir: Path, port: int) -> Path:
    """Where the daemon on this port writes the secret token every IPC request must carry.

    Named per port, so a daemon on another port never replaces the default
    daemon's token. The default port keeps the plain name the running daemon uses.

    Args:
        state_dir: The tool's state folder.
        port: The daemon's TCP port.

    Returns:
        The path of `token` (default port) or `token-<port>` inside it.
    """
    if port == DEFAULT_DAEMON_PORT:
        return state_dir / DAEMON_TOKEN_FILE_NAME
    return state_dir / f"{DAEMON_TOKEN_FILE_NAME}-{port}"
