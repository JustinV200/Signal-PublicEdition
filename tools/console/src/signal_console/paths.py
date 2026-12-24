"""Where the console keeps its state and where it finds the other Signal tools.

Every other module takes its paths from here (tests pass their own state folder).
Stdlib only.
"""

import os
import shutil
from collections.abc import Iterable
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[2]  # tools/console
REPO_ROOT = TOOL_ROOT.parents[1]
STATE_DIR = TOOL_ROOT / ".state"
WEB_DIST_DIR = TOOL_ROOT / "web" / "dist"

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_PORT = 8790

# Files in STATE_DIR.
DAEMON_FILE = "daemon.json"  # {pid, createTime, port, startedAt} of the running server
DESKTOP_KEY_FILE = "desktop-key"  # a desktop shell's key; absent means none may connect
LOCAL_KEY_FILE = "local-key"  # secret the CLI sends as LOCAL_KEY_HEADER
SESSION_DIGESTS_FILE = "session-digests.json"  # SHA-256 of the page tokens, never a token
HUB_FILE = "hub.json"  # {pid, createTime} of the voice hub `console hub start` started
HUB_LOG_FILE = "hub.log"  # that hub's stdout and stderr
HUB_PREV_LOG_FILE = "hub.prev.log"  # the hub.log before the last start (why the last hub died)
HISTORY_FILE = "history.jsonl"  # recent message/voice events, replayed on connect
SERVER_LOG_FILE = "server.log"  # output of a server `console open` started
TASKS_FILE = "tasks.json"  # the daemon's manager tasks, mirrored (packages/tasks)
SETTINGS_BACKUP_FILE = "settings.local.bak.json"  # settings.local.json before its last write
MODELS_LOCK_FILE = "models.lock"  # one model or effort pick written at a time
MODEL_SETTINGS_FILE = "model-settings.json"  # Settings > Models; the sessions daemon reads it
CEILING_FILE_NAME = "model-ceiling.json"  # highest model agents may use; every tool's copy reads it
REMOTE_CONFIG_FILE = "remote.json"  # the phone door's config; absent means the door is off
PHONE_DEVICES_FILE = "remote-devices.json"  # paired phones: label, token digest, times
# Settings > Named managers. The console is its only writer; the sessions daemon reads it.
NAMED_MANAGERS_FILE = "named-managers.json"
NAMED_MANAGERS_LOCK_FILE = "named-managers.lock"  # one change to them at a time

# The phone door listens here (127.0.0.1 only); `tailscale serve` publishes it on HTTPS 8443.
PHONE_LISTEN_PORT = 8791
PHONE_PUBLIC_PORT = 8443

LOCAL_KEY_HEADER = "X-Console-Key"
DESKTOP_KEY_HEADER = "X-Console-Desktop"

# The repo's .env (gitignored, the MCP servers' secrets): the console reads only SIGNAL_OWNER_NAME.
ENV_FILE_PATH = REPO_ROOT / ".env"

# The reviewer tiers, one row of which Settings > Models may change.
MODEL_RANKING_PATH = REPO_ROOT / "refdocs" / "model-ranking.md"

# Signal's local Claude Code settings: the console writes only `model` and `effortLevel` there.
LOCAL_SETTINGS_PATH = REPO_ROOT / ".claude" / "settings.local.json"

# Chromium browsers `console open` tries for the app window, best first (else the default browser).
# Windows: absolute install paths (Edge first, as before); Linux: names looked up on PATH.
WINDOWS_BROWSERS = tuple(
    Path(root) / sub
    for sub in (
        r"Microsoft\Edge\Application\msedge.exe",
        r"Google\Chrome\Application\chrome.exe",
        r"BraveSoftware\Brave-Browser\Application\brave.exe",
    )
    for root in (
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("LOCALAPPDATA", ""),
    )
    if root
)
LINUX_BROWSERS = (
    "microsoft-edge-stable",
    "microsoft-edge",
    "google-chrome-stable",
    "google-chrome",
    "chromium",
    "chromium-browser",
    "brave-browser",
)


def find_browser(candidates: Iterable[Path | str]) -> Path | None:
    """The first candidate that exists: a Path must be a file, a str is looked up on PATH."""
    for candidate in candidates:
        if isinstance(candidate, Path):
            if candidate.is_file():
                return candidate
        elif found := shutil.which(candidate):
            return Path(found)
    return None


# The browser `console open` starts, or (none installed) a path that doesn't exist, so it
# falls back to the default browser. Named EDGE_PATH for HealthPaths.edge_path's sake.
_IS_WINDOWS = os.name == "nt"
EDGE_PATH = find_browser(WINDOWS_BROWSERS if _IS_WINDOWS else LINUX_BROWSERS) or Path(
    WINDOWS_BROWSERS[0] if _IS_WINDOWS else "chromium"
)

# The voice hub (tools/audiohub). Its port is audiohub's default [ipc] port.
AUDIOHUB_ROOT = REPO_ROOT / "tools" / "audiohub"
HUB_TOKEN_PATH = AUDIOHUB_ROOT / ".cache" / "ipc-token"
# The hub's own {pid, create_time} record, written by every `audiohub run`; Stop falls back to it.
HUB_SELF_RECORD_PATH = AUDIOHUB_ROOT / ".cache" / "hub.json"
# shortcut: assumes audiohub.toml keeps the default port; read its [ipc] port if that changes.
HUB_PORT = 8765

# tools/usage keeps each session's running subagents here (format in its README).
USAGE_FILE_PATH = REPO_ROOT / "tools" / "usage" / ".state" / "usage.json"

# The whiteboard daemon writes its port and API token here.
WHITEBOARD_STATE_DIR = REPO_ROOT / "tools" / "whiteboard" / ".state"

# tools/browser's dedicated Edge profile: an msedge.exe using it is the desktop browser.
BROWSER_PROFILE_DIR = REPO_ROOT / "tools" / "browser" / ".profile"
