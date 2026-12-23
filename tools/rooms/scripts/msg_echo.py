"""The M4 message-transport proof: A sends B a frame over real iroh links and B's Python answers.

For each mode it makes two installs (like two_installs.py), has B admit A, runs a responder
thread on B that echoes every request, and checks: A's frame comes back echoed with A's node id
as the sender, the key exchange is X25519MLKEM768, the path is direct (or relay with --relay-only),
a 1,000,000-byte frame round-trips, A has exactly one link to B, and once B stops admitting A its
sends and hellos are refused and B's responder sees nothing. Prints one PASS/FAIL line per check;
exits 0 only when all pass.

Run from the repo root:
  uv run --project tools/rooms --frozen python tools/rooms/scripts/msg_echo.py
  [--mode direct|relay|both] [--keep]
"""

import argparse
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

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
from signal_rooms.sidecar import HttpSidecarLink, SidecarError, read_sidecar_state  # noqa: E402

BIG_FRAME_BYTES = 1_000_000
DIRECT_TRIES = 10
DIRECT_RETRY_S = 1.0
QUIET_S = 1.0


def link_of(install: Install) -> HttpSidecarLink:
    """A client for the install's running sidecar, from its sidecar.json."""
    path = install.state_dir / "sidecar.json"
    state = read_sidecar_state(path, json.loads(path.read_text())["pid"])
    assert state is not None, "sidecar.json isn't readable"
    return HttpSidecarLink(*state)


def encode(body: dict) -> bytes:
    """A section-1 request frame around `body`."""
    return json.dumps({"v": 1, "room": None, "t": "rpc", "b": body}).encode()


class Responder:
    """Answers every inbox request on `link` with the request body echoed back."""

    def __init__(self, link: HttpSidecarLink) -> None:
        self.handled = 0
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
                body = json.loads(item["frame"])["b"]
                reply = {"v": 1, "ok": True, "b": {"echo": body, "from": item["node_id"]}}
                self._link.inbox_reply(item["id"], json.dumps(reply).encode())
                self.handled += 1
            except SidecarError:
                time.sleep(0.2)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(5)


def send_first(a: HttpSidecarLink, b: Install, b_relay: str | None, frame: bytes) -> dict:
    """Send by node id only; if discovery doesn't resolve it, retry with B's relay url."""
    try:
        return a.send(b.node_id, frame)
    except SidecarError as error:
        print(f"discovery by node id did not resolve ({error}); retrying with B's relay url")
        return a.send(b.node_id, frame, relay_url=b_relay)


def reply_of(sent: dict) -> dict:
    return json.loads(sent["frame"])


def read_path(a: HttpSidecarLink, b: Install, want: str) -> str:
    """Resend until the path reads `want` (direct needs hole punching), at most 10 times."""
    path = ""
    for _ in range(DIRECT_TRIES):
        path = a.send(b.node_id, encode({"n": 2}))["path"]
        if path == want:
            break
        time.sleep(DIRECT_RETRY_S)
    return path


def refused_after_unadmit(
    a: Install, b: Install, links: tuple[HttpSidecarLink, HttpSidecarLink], rsp: Responder
) -> list:
    """B stops admitting A: A's send and daemon hello must fail and B must see nothing."""
    a_link, b_link = links
    b_link.admit([], hello_open=False)
    seen = rsp.handled
    try:
        a_link.send(b.node_id, encode({"n": 3}))
        send_error = ""
    except SidecarError as error:
        send_error = str(error)
    try:
        a.client.hello(b.node_id)
        hello_ok = True
    except DaemonError:
        hello_ok = False
    time.sleep(QUIET_S)
    return [
        ("not admitted" in send_error, f"unadmitted send is refused ({send_error!r})"),
        (rsp.handled == seen, "B's responder saw nothing after unadmit"),
        (not hello_ok, "A's hello is refused while B's hello_open is false"),
    ]


def run_checks(mode: str, a: Install, b: Install, b_relay: str | None) -> list:
    """The echo checks for one mode, with A and B already online."""
    a_link, b_link = link_of(a), link_of(b)
    b_link.admit([a.node_id], hello_open=True)
    rsp = Responder(b_link)
    try:
        sent = send_first(a_link, b, b_relay, encode({"n": 1}))
        print(f"A.send(B) -> {json.dumps({**sent, 'frame': sent['frame'].decode()})}")
        reply = reply_of(sent)
        want = "relay" if mode == "relay" else "direct"
        path = read_path(a_link, b, want)
        big = encode({"pad": "x" * (BIG_FRAME_BYTES - len(encode({"pad": ""})))})
        assert len(big) == BIG_FRAME_BYTES
        big_reply = reply_of(a_link.send(b.node_id, big, timeout_ms=30000))
        links = a_link.links()
        results = [
            (reply["b"]["echo"] == {"n": 1}, "B's Python echoed A's frame"),
            (reply["b"]["from"] == a.node_id, "the request came from A's node id"),
            (sent["kx"] == EXPECTED_KX, f"key exchange is {sent['kx']}"),
            (path == want, f"path is {path}"),
            (big_reply["b"]["echo"] == json.loads(big)["b"], "a 1,000,000-byte frame round-trips"),
            (len(links) == 1 and links[0]["node_id"] == b.node_id, f"A has {len(links)} link(s)"),
        ]
        return results + refused_after_unadmit(a, b, (a_link, b_link), rsp)
    finally:
        rsp.stop()


def run_mode(mode: str, root: Path) -> bool:
    """Run one mode ("direct" or "relay") and print its checks; True when all pass."""
    relay_only = mode == "relay"
    # The responder reads each inbox itself, so the daemons must not run sync.
    off = {"SIGNAL_ROOMS_SYNC_OFF": "1"}
    a = Install.create(root / mode / "a", "Echo A", extra_env=off)
    b = Install.create(root / mode / "b", "Echo B", extra_env=off)
    results: list[tuple[bool, str]] = []
    try:
        a.start(relay_only)
        b.start(relay_only)
        online = lambda s: s["sidecar"]["running"] and s["sidecar"]["home_relay"]  # noqa: E731
        a_status, b_status = (i.wait_until(online, ONLINE_WAIT_S) for i in (a, b))
        results.append((bool(a_status and b_status), "both installs online at a relay"))
        if a_status and b_status:
            results += run_checks(mode, a, b, b_status["sidecar"]["home_relay"])
    except (DaemonError, SidecarError) as error:
        results.append((False, f"call failed: {error}"))
    finally:
        a.stop()
        b.stop()
    return report(mode, results)


def main() -> int:
    """Parse args, run the modes, print the summary; the process exit code."""
    parser = argparse.ArgumentParser(description="A sends B frames over real iroh links.")
    parser.add_argument("--mode", choices=("direct", "relay", "both"), default="both")
    parser.add_argument("--keep", action="store_true", help="keep the temp state folders")
    args = parser.parse_args()
    if find_sidecar() is None:
        print(
            "no sidecar binary: build it (tools/rooms/sidecar/README.md), put it in "
            "tools/rooms/bin/"
        )
        return EXIT_NO_SIDECAR
    root = Path(tempfile.mkdtemp(prefix="signal-rooms-echo-"))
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
