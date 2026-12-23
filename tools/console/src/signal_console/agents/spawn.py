"""Start the sessions daemon in the background (`python -m claude_sessions serve`).

Runs through `uv run --project tools/sessions`, so the console needs no import of
that tool. The daemon outlives the console (own session, no window). On Linux, an
installed `signal-sessions.service` of this checkout is started through systemd
instead, so the two never fight over the port.
"""

import os
import shutil

from signal_console.launch import clean_env, spawn_detached
from signal_console.paths import REPO_ROOT
from signal_console.systemd_unit import runs_this_checkout, start_unit

SESSIONS_ROOT = REPO_ROOT / "tools" / "sessions"
SESSIONS_STATE_DIR = SESSIONS_ROOT / ".state"
DAEMON_LOG_NAME = "daemon.log"
DEFAULT_DAEMON_PORT = 8766
# setup's unit for the daemon (tools/setup, autostart); it serves the default port.
SESSIONS_UNIT = "signal-sessions.service"


def spawn_daemon(port: int) -> None:
    """Start the daemon on `port`: through its systemd unit, else logging to its state folder.

    Raises:
        OSError: uv isn't on PATH, or the process or the unit couldn't be started.
    """
    if port == DEFAULT_DAEMON_PORT and runs_this_checkout(SESSIONS_UNIT, "sessions"):
        start_unit(SESSIONS_UNIT)  # the caller waits for its ping, as for one started here
        return
    uv = shutil.which("uv")
    if uv is None:
        raise OSError("uv isn't on PATH")
    command = [uv, "run", "--project", str(SESSIONS_ROOT), "--frozen", "--no-sync"]
    command += ["python", "-m", "claude_sessions", "serve", "--port", str(port)]
    SESSIONS_STATE_DIR.mkdir(parents=True, exist_ok=True)
    with (SESSIONS_STATE_DIR / DAEMON_LOG_NAME).open("ab") as log_file:
        spawn_detached(command, SESSIONS_ROOT, log_file, clean_env(os.environ))
