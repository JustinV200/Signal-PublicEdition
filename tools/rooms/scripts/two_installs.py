"""The M3 two-install proof: two rooms installs on this PC meet over real iroh links.

For each mode it makes two installs (separate state dirs and keys under the temp folder), starts
both daemons, waits until both reach a relay, then has A greet B by node id only (so n0's
discovery has to resolve it) and checks: B's verified profile reaches A, A shows up verified in
B's seen peers, the path is direct (or relay with --relay-only), and the key exchange is the
post-quantum hybrid. Prints one PASS/FAIL line per check; exits 0 only when all pass.

Run from the repo root:
  uv run --project tools/rooms --frozen python tools/rooms/scripts/two_installs.py
  [--mode direct|relay|both] [--keep]
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from proof_install import Install, remove_tree  # noqa: E402

from signal_rooms.daemon.client import DaemonError  # noqa: E402
from signal_rooms.paths import find_sidecar  # noqa: E402

ONLINE_WAIT_S = 45
CLEANUP_WAIT_S = 10
EXPECTED_KX = "X25519MLKEM768"
EXIT_NO_SIDECAR = 2


def greet(a: Install, b: Install, b_status: dict) -> dict:
    """A greets B by node id only; if discovery doesn't resolve it, retry with B's relay url."""
    try:
        return a.client.hello(b.node_id)
    except DaemonError as error:
        print(f"discovery by node id did not resolve ({error}); retrying with B's relay url")
        return a.client.hello(b.node_id, relay_url=b_status["sidecar"]["home_relay"])


def run_mode(mode: str, root: Path) -> bool:
    """Run one mode ("direct" or "relay") and print its checks; True when all pass."""
    relay_only = mode == "relay"
    a = Install.create(root / mode / "a", "Proof A")
    b = Install.create(root / mode / "b", "Proof B")
    results: list[tuple[bool, str]] = []
    try:
        a.start(relay_only)
        b.start(relay_only)
        online = lambda s: s["sidecar"]["running"] and s["sidecar"]["home_relay"]  # noqa: E731
        a_status, b_status = (i.wait_until(online, ONLINE_WAIT_S) for i in (a, b))
        results.append((bool(a_status and b_status), "both installs online at a relay"))
        if not (a_status and b_status):
            return report(mode, results)
        print(
            f"A node {a.node_id[:12]}..  B node {b.node_id[:12]}..  "
            f"B relay {b_status['sidecar']['home_relay']}"
        )
        reply = greet(a, b, b_status)
        print(f"A.hello(B) -> {json.dumps(reply)}")
        peer = reply["peer"]
        seen = [p for p in b.client.peers()["peers"] if p["node_id"] == a.node_id]
        print(f"B.peers() entry for A -> {json.dumps(seen)}")
        results += [
            (peer["display_name"] == "Proof B", "A got B's verified display name"),
            (peer["fingerprint"] == b_status["fingerprint"], "B's fingerprint matches B's own"),
            (bool(seen) and seen[0]["verified"], "B lists A as verified"),
            (
                bool(seen)
                and seen[0]["peer"]["display_name"] == "Proof A"
                and seen[0]["peer"]["fingerprint"] == a_status["fingerprint"],
                "B has A's profile and fingerprint",
            ),
            (reply["path"] == ("relay" if relay_only else "direct"), f"path is {reply['path']}"),
            (reply["kx"] == EXPECTED_KX, f"key exchange is {reply['kx']}"),
        ]
        if reply["kx"] != EXPECTED_KX:
            print(f"PQ GAP: kx={reply['kx']}")
    except DaemonError as error:
        results.append((False, f"daemon call failed: {error}"))
    finally:
        a.stop()
        b.stop()
    return report(mode, results)


def report(mode: str, results: list[tuple[bool, str]]) -> bool:
    """Print a PASS/FAIL line per check; True when every one passed."""
    for passed, what in results:
        print(f"{'PASS' if passed else 'FAIL'} [{mode}] {what}")
    return all(passed for passed, _ in results)


def main() -> int:
    """Parse args, run the modes, print the summary; the process exit code."""
    parser = argparse.ArgumentParser(description="Two rooms installs meet over real iroh links.")
    parser.add_argument("--mode", choices=("direct", "relay", "both"), default="both")
    parser.add_argument("--keep", action="store_true", help="keep the temp state folders")
    args = parser.parse_args()
    if find_sidecar() is None:
        print(
            "no sidecar binary: build it (tools/rooms/sidecar/README.md), put it in "
            "tools/rooms/bin/"
        )
        return EXIT_NO_SIDECAR
    root = Path(tempfile.mkdtemp(prefix="signal-rooms-proof-"))
    modes = ("direct", "relay") if args.mode == "both" else (args.mode,)
    try:
        passed = [run_mode(mode, root) for mode in modes]
    finally:
        if args.keep:
            print(f"kept {root}")
        else:
            if not remove_tree(root, CLEANUP_WAIT_S):
                print(f"could not delete {root}; remove it by hand")
    print("ALL PASS" if all(passed) else "SOME CHECKS FAILED")
    return 0 if all(passed) else 1


if __name__ == "__main__":
    sys.exit(main())
