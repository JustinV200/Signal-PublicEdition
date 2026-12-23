"""The M4 pairing-transport proof: B reaches A's rendezvous endpoint over real iroh links.

For each mode it makes two installs (like msg_echo.py). A admits nobody and opens a rendezvous on
a random key; B derives the rendezvous node id from that key itself and dials it by node id
only, from its main endpoint. A's Python recorder echoes each request. Checks: the echo matches
and the item is tagged `via: pair` with the rendezvous id and B's real node id; the key exchange
is X25519MLKEM768; the path is direct (or relay with --mode relay); B's ordinary send to A is
still refused (nothing is admitted); after `rendezvous_close` B's dial fails; a rendezvous with a
5 s ttl works once and then stops. Prints one PASS/FAIL line per check; exits 0 only when all
pass, 2 when there is no sidecar binary.

Run from the repo root:
  uv run --project tools/rooms --frozen python tools/rooms/scripts/pair_echo.py
  [--mode direct|relay|both] [--keep]
"""

import argparse
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402
from msg_echo import encode, link_of  # noqa: E402
from proof_install import Install, remove_tree  # noqa: E402
from two_installs import (  # noqa: E402
    CLEANUP_WAIT_S,
    EXIT_NO_SIDECAR,
    EXPECTED_KX,
    ONLINE_WAIT_S,
    report,
)

from signal_rooms.daemon.client import DaemonError  # noqa: E402
from signal_rooms.paths import find_sidecar  # noqa: E402
from signal_rooms.sidecar import HttpSidecarLink, SidecarError  # noqa: E402

KEY_BYTES = 32
OPEN_TTL_S = 120
SHORT_TTL_S = 5
# pkarr publishing lags behind the open, so the first dials may not resolve yet.
DIAL_WINDOW_S = 60
DIAL_RETRY_S = 2.0
DIRECT_TRIES = 10
DIRECT_RETRY_S = 1.0
DEAD_DIAL_MS = 5000


def rendezvous_id(key: bytes) -> str:
    """The node id a rendezvous key gives (Ed25519 public key, lowercase hex)."""
    public = Ed25519PrivateKey.from_private_bytes(key).public_key()
    return public.public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


class Recorder:
    """Answers every inbox request on `link`, echoing its body, and keeps each item seen."""

    def __init__(self, link: HttpSidecarLink) -> None:
        self.items: list[dict] = []
        self._link = link
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                item = self._link.inbox_next(1000)
                if item is None:
                    continue
                self.items.append(item)
                body = json.loads(item["frame"])["b"]
                reply = {"v": 1, "ok": True, "b": {"echo": body, "from": item["node_id"]}}
                self._link.inbox_reply(item["id"], json.dumps(reply).encode())
            except SidecarError:
                time.sleep(0.2)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(5)


def dial_until(b_link: HttpSidecarLink, node_id: str, frame: bytes) -> dict | None:
    """Dial by node id only, retrying while the rendezvous isn't resolvable yet."""
    deadline = time.monotonic() + DIAL_WINDOW_S
    while True:
        try:
            return b_link.rendezvous_dial(node_id, frame)
        except SidecarError as error:
            if time.monotonic() >= deadline:
                print(f"dial never resolved: {error}")
                return None
            time.sleep(DIAL_RETRY_S)


def dial_fails(b_link: HttpSidecarLink, node_id: str) -> bool:
    """True when a dial now is refused (the rendezvous is gone)."""
    try:
        b_link.rendezvous_dial(node_id, encode({"n": 9}), timeout_ms=DEAD_DIAL_MS)
    except SidecarError:
        return True
    return False


def read_path(b_link: HttpSidecarLink, node_id: str, want: str) -> str:
    """Redial until the path reads `want` (direct needs hole punching), at most 10 times."""
    path = ""
    for _ in range(DIRECT_TRIES):
        path = b_link.rendezvous_dial(node_id, encode({"n": 2}))["path"]
        if path == want:
            break
        time.sleep(DIRECT_RETRY_S)
    return path


def ttl_checks(a_link: HttpSidecarLink, b_link: HttpSidecarLink) -> list:
    """A short-lived rendezvous works once, then stops after its ttl."""
    key = os.urandom(KEY_BYTES)
    opened = a_link.rendezvous_open(key, SHORT_TTL_S)
    node_id = opened["node_id"]
    # Discovery by node id alone can take longer than the ttl, and the first check already
    # proves it, so this one hands over A's relay and addresses as hints.
    hints = {"relay_url": a_link.status()["home_relay"], "addrs": opened["direct_addrs"]}
    try:
        first = b_link.rendezvous_dial(node_id, encode({"n": 4}), **hints)
    except SidecarError as error:
        print(f"short dial failed: {error}")
        first = None
    time.sleep(SHORT_TTL_S + 3)
    return [
        (first is not None, f"a {SHORT_TTL_S} s rendezvous pairs once"),
        (dial_fails(b_link, node_id), f"and fails after its {SHORT_TTL_S} s ttl"),
    ]


def run_checks(mode: str, a: Install, b: Install) -> list:
    """The pairing checks for one mode, with A and B already online."""
    a_link, b_link = link_of(a), link_of(b)
    a_link.admit([], hello_open=True)
    recorder = Recorder(a_link)
    try:
        key = os.urandom(KEY_BYTES)
        opened = a_link.rendezvous_open(key, OPEN_TTL_S)
        node_id = rendezvous_id(key)
        sent = dial_until(b_link, node_id, encode({"n": 1}))
        if sent is None:
            return [(False, "B reached the rendezvous by node id only")]
        reply = json.loads(sent["frame"])["b"]
        item = recorder.items[0]
        want = "relay" if mode == "relay" else "direct"
        path = read_path(b_link, node_id, want)
        try:
            b_link.send(a.node_id, encode({"n": 3}))
            send_error = ""
        except SidecarError as error:
            send_error = str(error)
        closed = a_link.rendezvous_close(node_id)
        results = [
            (opened["node_id"] == node_id, "the sidecar's rendezvous id matches the derived one"),
            (reply["echo"] == {"n": 1}, "A's Python echoed B's frame"),
            (item["via"] == "pair" and item["rendezvous"] == node_id, "item is via pair"),
            (reply["from"] == b.node_id, "the request came from B's main node id"),
            (sent["kx"] == EXPECTED_KX, f"key exchange is {sent['kx']}"),
            (path == want, f"path is {path}"),
            ("not admitted" in send_error, f"B's msg send to A is refused ({send_error!r})"),
            (closed and dial_fails(b_link, node_id), "after close, B's dial fails"),
        ]
        return results + ttl_checks(a_link, b_link)
    finally:
        recorder.stop()


def run_mode(mode: str, root: Path) -> bool:
    """Run one mode ("direct" or "relay") and print its checks; True when all pass."""
    relay_only = mode == "relay"
    # The scenario reads A's inbox itself, so the daemons must not run sync.
    off = {"SIGNAL_ROOMS_SYNC_OFF": "1"}
    a = Install.create(root / mode / "a", "Pair A", extra_env=off)
    b = Install.create(root / mode / "b", "Pair B", extra_env=off)
    results: list[tuple[bool, str]] = []
    try:
        a.start(relay_only)
        b.start(relay_only)
        online = lambda s: s["sidecar"]["running"] and s["sidecar"]["home_relay"]  # noqa: E731
        a_status, b_status = (i.wait_until(online, ONLINE_WAIT_S) for i in (a, b))
        results.append((bool(a_status and b_status), "both installs online at a relay"))
        if a_status and b_status:
            results += run_checks(mode, a, b)
    except (DaemonError, SidecarError) as error:
        results.append((False, f"call failed: {error}"))
    finally:
        a.stop()
        b.stop()
    return report(mode, results)


def main() -> int:
    """Parse args, run the modes, print the summary; the process exit code."""
    parser = argparse.ArgumentParser(description="B reaches A's rendezvous over real iroh links.")
    parser.add_argument("--mode", choices=("direct", "relay", "both"), default="both")
    parser.add_argument("--keep", action="store_true", help="keep the temp state folders")
    args = parser.parse_args()
    if find_sidecar() is None:
        print(
            "no sidecar binary: build it (tools/rooms/sidecar/README.md), put it in "
            "tools/rooms/bin/"
        )
        return EXIT_NO_SIDECAR
    root = Path(tempfile.mkdtemp(prefix="signal-rooms-pair-"))
    modes = ("direct", "relay") if args.mode == "both" else (args.mode,)
    try:
        passed = [run_mode(mode, root) for mode in modes]
    finally:
        if args.keep:
            print(f"kept {root}")
        elif not remove_tree(root, CLEANUP_WAIT_S):
            print(f"could not delete {root}; remove it by hand")
    print("ALL PASS" if all(passed) else "SOME CHECKS FAILED")
    return 0 if all(passed) else 1


if __name__ == "__main__":
    sys.exit(main())
