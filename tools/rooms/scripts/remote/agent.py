"""The proof agent: runs on the other PC, started over ssh by pipe.py.

Reads one JSON request per line from stdin and writes one reply per line to stdout. It works only
under its own temp folder, on installs and clones it made itself. When the pipe closes it stops
every daemon it started and deletes the folder (unless the host asked to keep it).
"""

import contextlib
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "room_proof"), str(SCRIPTS.parent / "tests")]

from processes import kill_children_with_me  # noqa: E402
from proof_install import remove_tree  # noqa: E402

from remote.codec import decode, encode  # noqa: E402
from remote.ops.cli import cli_ops  # noqa: E402
from remote.ops.files import Root  # noqa: E402
from remote.ops.installs import Installs  # noqa: E402
from signal_rooms.daemon.client import DaemonError  # noqa: E402

CLEANUP_WAIT_S = 10
# On disk: /tmp can be a small tmpfs, below Rooms' free-space reserve, which then refuses
# every file, share and skill delivery to an install here.
TEMP_PARENT = "/var/tmp"


def serve(ops: dict, lines, out) -> None:
    """Answer requests until the pipe closes or the host says `close`."""
    for line in lines:
        request = decode(line, Path)
        try:
            reply = {"value": ops[request["op"]](*request["args"])}
        except subprocess.CalledProcessError as error:
            words = str(error.stderr or error)
            reply = {"error": words, "kind": "CalledProcessError", "code": error.returncode}
        except DaemonError as error:  # expected: the host raises it for the scenario
            reply = {"error": str(error), "kind": type(error).__name__}
        except Exception as error:  # reported to the host, which fails the check
            reply = {"error": str(error), "kind": type(error).__name__}
            if hasattr(error, "status"):  # SidecarError's HTTP status
                reply["status"] = error.status
        out.write(encode(reply, Path))
        out.flush()


def main() -> int:
    """Run the agent on stdin and stdout; the exit code."""
    kill_children_with_me()
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)  # a dropped ssh must still clean up
    # The protocol owns stdout: anything else that prints goes to stderr.
    out, sys.stdout = sys.stdout, sys.stderr
    folder = Path(tempfile.mkdtemp(prefix="signal-rooms-room-proof-", dir=TEMP_PARENT))
    root = Root(folder)
    installs = Installs(root)
    keep: set[bool] = set()
    ops = {**root.ops(), **installs.ops(), **cli_ops(root)}
    ops["new_cluster"] = lambda label: _new_cluster(folder, label)
    ops["keep"] = lambda: keep.add(True)
    try:
        serve(ops, sys.stdin, out)
    finally:
        installs.stop_all()
        if keep:
            print(f"agent: kept {folder}", file=sys.stderr)
        elif not remove_tree(folder, CLEANUP_WAIT_S):
            print(f"agent: could not delete {folder}", file=sys.stderr)
        with contextlib.suppress(OSError):
            out.close()
    return 0


def _new_cluster(folder: Path, label: str) -> Path:
    """An empty folder for one scenario's installs."""
    if not label.isalnum():
        label = "".join(c for c in label if c.isalnum())
    return Path(tempfile.mkdtemp(prefix=f"{label}-", dir=folder))


if __name__ == "__main__":
    sys.exit(main())
