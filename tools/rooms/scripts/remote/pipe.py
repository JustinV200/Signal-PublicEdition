"""Host side of the pipe: one long-lived `ssh ... python -u agent.py` per remote PC.

The ssh options (key file, BatchMode, ...) come from SIGNAL_PROOF_SSH and the remote checkout's
folder from SIGNAL_PROOF_REMOTE_DIR, so no address or key path is ever in the repo. Requests are
sent one at a time.
"""

import os
import shlex
import subprocess
import threading
from typing import Any

from remote.codec import decode, encode
from remote.path import RemotePath
from signal_rooms.daemon.client import DaemonError, DaemonNotRunningError
from signal_rooms.sidecar import SidecarError

SSH_ENV = "SIGNAL_PROOF_SSH"
DIR_ENV = "SIGNAL_PROOF_REMOTE_DIR"
DEFAULT_DIR = "signal-vmproof"
CLOSE_WAIT_S = 90
# Run in the remote checkout (relative to the login folder). uv isn't on a non-login PATH.
REMOTE_COMMAND = (
    'cd {folder} && PATH="$HOME/.local/bin:$PATH" UV_PYTHON_INSTALL_DIR="$PWD/.tools/uv-python" '
    "exec tools/rooms/.venv/bin/python -u tools/rooms/scripts/remote/agent.py"
)
# What the agent reports, raised here as the same type the local call would raise.
ERRORS = {
    "DaemonError": DaemonError,
    "DaemonNotRunningError": DaemonNotRunningError,
    "FileNotFoundError": FileNotFoundError,
    "OSError": OSError,
    "SidecarError": SidecarError,
}


class RemoteError(RuntimeError):
    """The agent is gone, or an op failed with a type that has no local twin."""


def ssh_command(destination: str) -> list[str]:
    """The ssh command line that starts the agent on `destination` (user@host)."""
    options = shlex.split(os.environ.get(SSH_ENV, ""), posix=os.name != "nt")
    folder = shlex.quote(os.environ.get(DIR_ENV, DEFAULT_DIR))
    return ["ssh", *options, destination, REMOTE_COMMAND.format(folder=folder)]


class Pipe:
    """A running agent. `call` runs one op there; `close` ends the agent and all it started."""

    def __init__(self, command: list[str]) -> None:
        self._process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8"
        )
        self._lock = threading.Lock()

    def path(self, text: str) -> RemotePath:
        """A path on the remote PC."""
        return RemotePath(self, text)

    def call(self, op: str, *args: Any) -> Any:
        """Run `op` on the agent and return its value.

        Raises:
            DaemonError, SidecarError, OSError, subprocess.CalledProcessError: as the same
                work raises here.
            RemoteError: any other failure, or the pipe closed.
        """
        with self._lock:
            try:
                self._process.stdin.write(encode({"op": op, "args": args}, RemotePath))
                self._process.stdin.flush()
                line = self._process.stdout.readline()
            except OSError as error:
                raise RemoteError(f"the agent's pipe broke during {op}: {error}") from error
        if not line:
            raise RemoteError(f"the agent ended during {op} (exit {self._process.poll()})")
        reply = decode(line, self.path)
        if "error" not in reply:
            return reply["value"]
        kind, words = reply["kind"], reply["error"]
        if kind == "CalledProcessError":
            raise subprocess.CalledProcessError(reply["code"], op, stderr=words)
        if kind == "SidecarError":
            raise SidecarError(words, reply.get("status"))
        if kind in ERRORS:
            raise ERRORS[kind](words)
        raise RemoteError(f"{op} failed on the other PC: {kind}: {words}")

    def close(self) -> None:
        """Close the agent's stdin, which tells it to stop everything, and wait for it."""
        try:
            self._process.stdin.close()
            self._process.wait(CLOSE_WAIT_S)
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"the remote agent didn't end cleanly ({error}); killing ssh")
            self._process.kill()
