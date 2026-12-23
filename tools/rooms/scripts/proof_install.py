"""One throwaway rooms install (own state dir, own daemon) for the proof script and the tests.

`Install.create` makes the identity, profile and default relays in a fresh folder; `start` runs
`python -m signal_rooms daemon` against it with SIGNAL_ROOMS_STATE_DIR set; `stop` ends it. The
daemon's sidecar sees stdin close when the daemon dies and exits by itself; one that hangs is
killed (only if it is really the sidecar). `rooms_home` and `extra_env` give each install its own
room folders and settings, so several installs can share one PC.
"""

import contextlib
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

from processes import is_alive, kill_if_hung, wait_for_exit  # noqa: F401  (re-exported)

from signal_rooms.daemon.client import DaemonClient, DaemonError
from signal_rooms.identity import Profile, create_identity, save_profile
from signal_rooms.paths import REPO_ROOT, ROOMS_HOME_ENV, SIDECAR_NAME, STATE_DIR_ENV
from signal_rooms.relays import RelayConfig, save_relays

POLL_S = 0.5
STOP_WAIT_S = 10
SIDECAR_IMAGE = SIDECAR_NAME  # the executable name stop is allowed to kill


def remove_tree(root: Path, timeout_s: float) -> bool:
    """Delete a folder, retrying while something still holds a file; True when it's gone."""
    deadline = time.monotonic() + timeout_s

    def retry_writable(function, path, _error):  # git leaves read-only objects behind
        with contextlib.suppress(OSError):  # still held: the loop tries again
            os.chmod(path, stat.S_IWRITE)
            function(path)

    while root.exists():
        shutil.rmtree(root, onexc=retry_writable)
        if root.exists():
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_S)
    return True


class Install:
    """A rooms install in `state_dir`, with its daemon process once started."""

    def __init__(
        self,
        state_dir: Path,
        node_id: str,
        rooms_home: Path | None = None,
        extra_env: Mapping[str, str] | None = None,
    ) -> None:
        self.state_dir = state_dir
        self.node_id = node_id
        self.rooms_home = rooms_home
        self.extra_env = dict(extra_env or {})
        self.client = DaemonClient(state_dir)
        # Acts as the Signal console for signing routes (token read from daemon.json).
        self.console = DaemonClient(state_dir, console=True)
        self._process: subprocess.Popen | None = None

    @classmethod
    def create(
        cls,
        state_dir: Path,
        display_name: str,
        rooms_home: Path | None = None,
        relays: RelayConfig | None = None,
        extra_env: Mapping[str, str] | None = None,
    ) -> "Install":
        """Make the identity, profile and relay list (default: public) in a new folder."""
        state_dir.mkdir(parents=True, exist_ok=True)
        if rooms_home is not None:
            rooms_home.mkdir(parents=True, exist_ok=True)
        identity = create_identity(state_dir)
        save_profile(state_dir, Profile(display_name, socket.gethostname()))
        save_relays(state_dir, relays or RelayConfig())
        return cls(state_dir, identity.endpoint_id, rooms_home, extra_env)

    def env(self) -> dict[str, str]:
        """The daemon's environment: ours plus this install's state dir, rooms home and extras."""
        env = {**os.environ, STATE_DIR_ENV: str(self.state_dir)}
        if self.rooms_home is not None:
            env[ROOMS_HOME_ENV] = str(self.rooms_home)
        return {**env, **self.extra_env}

    def start(self, relay_only: bool = False) -> None:
        """Run the daemon (diagnostic `--relay-only` when asked); its log is `run.log`."""
        command = [sys.executable, "-m", "signal_rooms", "daemon"]
        command += ["--relay-only"] if relay_only else []
        with open(self.state_dir / "run.log", "ab") as log:
            self._process = subprocess.Popen(
                command,
                cwd=REPO_ROOT,
                env=self.env(),
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
            )

    def stop(self) -> bool:
        """End the daemon, then its sidecar (it holds sidecar.log open); a hung sidecar is killed.

        Returns False when something was still running afterwards.
        """
        sidecar_pid = self._sidecar_pid()
        process = self._process
        stopped = True
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(STOP_WAIT_S)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if sidecar_pid is not None:
            stopped = kill_if_hung(sidecar_pid, SIDECAR_IMAGE, STOP_WAIT_S)
        return stopped

    def _sidecar_pid(self) -> int | None:
        """The running sidecar's pid from sidecar.json, or None when unreadable."""
        try:
            return int(json.loads((self.state_dir / "sidecar.json").read_text())["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def status(self) -> dict | None:
        """The daemon's status, or None while it isn't answering yet."""
        try:
            return self.client.status()
        except DaemonError:
            return None

    def wait_until(self, ready: Callable[[dict], bool], timeout_s: float) -> dict | None:
        """Poll status until `ready(status)` holds and return it; None when time runs out."""
        deadline = time.monotonic() + timeout_s
        status = self.status()
        while time.monotonic() < deadline and not (status and ready(status)):
            time.sleep(POLL_S)
            status = self.status()
        return status if status and ready(status) else None
