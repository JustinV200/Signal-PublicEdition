"""SidecarSupervisor: runs the iroh sidecar as a child process and restarts it when it dies.

Spawn, wait until it has written sidecar.json, send /v1/start, wait for it to exit, back off,
repeat. The sidecar's parent-death rule is stdin EOF: we hold its stdin pipe and never write,
so if this process dies the pipe closes and the sidecar exits by itself. No secret goes in argv
or env: the endpoint seed travels only in the /v1/start loopback body.
"""

import logging
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from signal_rooms.identity import IdentityError
from signal_rooms.owner_only import restrict_to_owner
from signal_rooms.secrets import SecretStoreError
from signal_rooms.sidecar.client import HttpSidecarLink, SidecarError, read_sidecar_state

logger = logging.getLogger(__name__)

STATE_FILE_NAME = "sidecar.json"
LOG_FILE_NAME = "sidecar.log"
READY_TIMEOUT_S = 10.0
READY_POLL_S = 0.05
EXIT_POLL_S = 0.2
GRACEFUL_STOP_S = 2.0
TERMINATE_WAIT_S = 5.0
BACKOFF_FIRST_S = 1.0
BACKOFF_MAX_S = 30.0
HEALTHY_AFTER_S = 60.0


class SidecarStartError(Exception):
    """The sidecar didn't come up: no state file in time, a refused start or the wrong node id."""


# What a run can fail with and still be retried. start_body decrypts the endpoint seed, which can
# fail long after the first start (a keyring that locks); that must never kill the thread.
RUN_ERRORS = (SidecarStartError, SidecarError, IdentityError, SecretStoreError, OSError, ValueError)


@dataclass
class SidecarSupervisor:
    """Owns the sidecar child. `run` blocks (give it a thread); the rest is thread-safe.

    Attributes:
        binary: The sidecar executable.
        state_dir: Where sidecar.json and sidecar.log live.
        start_body: Builds the /v1/start body fresh on each spawn (so a reload re-signs).
        expected_node_id: The node id the endpoint key must produce; a mismatch kills the child.
    """

    binary: Path
    state_dir: Path
    start_body: Callable[[], dict]
    expected_node_id: str
    _child: subprocess.Popen | None = field(default=None, init=False, repr=False)
    _link: HttpSidecarLink | None = field(default=None, init=False, repr=False)
    _restarts: int = field(default=0, init=False, repr=False)
    _respawn_now: bool = field(default=False, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    @property
    def restarts(self) -> int:
        """How many times the sidecar has been started again after the first start."""
        return self._restarts

    def link(self) -> HttpSidecarLink | None:
        """The live link, or None while the sidecar isn't running and started."""
        return self._link

    def restart(self) -> None:
        """End the child now; `run` respawns it at once (no backoff)."""
        self._respawn_now = True
        self._end_child()

    def run(self, stop: threading.Event) -> None:
        """Supervise until `stop` is set, then end the child."""
        delay = BACKOFF_FIRST_S
        first = True
        while not stop.is_set():
            if not first:
                self._restarts += 1
            first = False
            began = time.monotonic()
            try:
                self._run_child(stop)
            except RUN_ERRORS as error:
                logger.error("sidecar run failed: %s", error)
            finally:
                self._link = None
                self._end_child()
            if time.monotonic() - began >= HEALTHY_AFTER_S:
                delay = BACKOFF_FIRST_S
            if self._respawn_now:
                self._respawn_now = False
            elif stop.wait(delay):
                break
            else:
                delay = min(delay * 2, BACKOFF_MAX_S)
        self._end_child()

    def _run_child(self, stop: threading.Event) -> None:
        state_file = self.state_dir / STATE_FILE_NAME
        _prepare_state_file(state_file)
        child = self._spawn(state_file)
        port, token = self._wait_ready(child, state_file)
        link = HttpSidecarLink(port, token)
        node_id = link.start(self.start_body())
        if node_id != self.expected_node_id:
            raise SidecarStartError("the sidecar's node id doesn't match the endpoint key")
        self._link = link
        logger.info("sidecar running (pid %s)", child.pid)
        while child.poll() is None and not stop.wait(EXIT_POLL_S):
            pass

    def _spawn(self, state_file: Path) -> subprocess.Popen:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with open(self.state_dir / LOG_FILE_NAME, "ab") as log:
            child = subprocess.Popen(
                [str(self.binary), "--state-file", str(state_file)],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=log,
                creationflags=flags,
            )
        with self._lock:
            self._child = child
        return child

    def _wait_ready(self, child: subprocess.Popen, state_file: Path) -> tuple[int, str]:
        deadline = time.monotonic() + READY_TIMEOUT_S
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise SidecarStartError(f"the sidecar exited at once (code {child.returncode})")
            state = read_sidecar_state(state_file, child.pid)
            if state is not None:
                return state
            time.sleep(READY_POLL_S)
        raise SidecarStartError("the sidecar didn't write its state file in time")

    def _end_child(self) -> None:
        """Stop the child: close its stdin (its own exit signal), then terminate, then kill."""
        with self._lock:
            child, self._child = self._child, None
        if child is None or child.poll() is not None:
            return
        if child.stdin is not None:
            child.stdin.close()
        try:
            child.wait(GRACEFUL_STOP_S)
            return
        except subprocess.TimeoutExpired:
            child.terminate()
        try:
            child.wait(TERMINATE_WAIT_S)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def _prepare_state_file(path: Path) -> None:
    """Replace any old sidecar.json with an empty owner-only one, before the token goes in."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    path.touch()
    restrict_to_owner(path)
