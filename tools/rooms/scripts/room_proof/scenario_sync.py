"""Scenario sync: four installs, one room; logs and chat items sync over real iroh links.

A owns a room with B and C as members; D is a stranger. Only A starts with the whole log (B and C
hold just the create entry and must pull the rest). Checks: the three members end up on one log
head with hello closed (D is refused, A16); with C off, A's three chat lines reach B with their
fields; with A also off and C back, C catches up from B alone.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.sync_room import RoomLog  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, is_online, make_room, room_status  # noqa: E402
from msg_echo import link_of  # noqa: E402
from proof_install import Install  # noqa: E402
from two_installs import greet  # noqa: E402

from signal_rooms.daemon.client import DaemonError  # noqa: E402
from signal_rooms.sidecar import SidecarError  # noqa: E402
from signal_rooms.wire import encode_request  # noqa: E402

INSTALLS = ("a", "b", "c", "d")
CONVERGE_WAIT_S = 90
CATCH_UP_WAIT_S = 120
ONLINE_WAIT_S = 60


def _held(install: Install, room: str, hashes: list[str]) -> dict | None:
    """/sync/has for the hashes, once all of them are accepted with their fields."""
    reply = call(install, "/sync/has", {"room": room, "hashes": hashes})
    done = reply and len(reply["accepted"]) == len(reply["with_fields"]) == len(hashes)
    return reply if done else None


def _refused_checks(cluster: Cluster) -> list[Check]:
    """D, a stranger, can no longer greet A or send B a frame (hello closed, admission by log)."""
    a, b, d = cluster["a"], cluster["b"], cluster["d"]
    try:
        greet(d, a, a.status())
        greet_refused = False
    except DaemonError:
        greet_refused = True
    frame = encode_request("heads", "ab" * 32, {"log": [], "items": []})
    try:
        link_of(d).send(b.node_id, frame, relay_url=b.status()["sidecar"]["home_relay"])
        send_refused = False
    except SidecarError as error:
        print(f"D's frame to B: {error}")
        send_refused = True
    return [
        (greet_refused, "D's hello to A is refused once A has a room"),
        (send_refused, "D's frame to B is refused (not admitted)"),
    ]


def _catch_up_checks(cluster: Cluster, log: RoomLog, hashes: list[str]) -> list[Check]:
    """A and C are off; C comes back and must get the items from B alone."""
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    a.stop()
    c.start(cluster.options.relay_only)
    online = c.wait_until(is_online, ONLINE_WAIT_S) is not None
    got = wait_for(lambda: _held(c, log.room, hashes), CATCH_UP_WAIT_S)
    status = room_status(c, log.room)
    peers = {p["node"]: p for p in status["row"]["peers"]} if status else {}
    from_b = peers.get(b.node_id, {}).get("last_pull_ok")
    from_a = peers.get(a.node_id, {}).get("last_pull_ok")
    return [
        (online, "C is back online"),
        (got is not None, "C holds all three items with their fields (A was off)"),
        (from_b is not None, "C's last good pull was from B"),
        (from_a is None, "C never pulled from A since its restart"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The sync checks, in the order of the scenario description."""
    a, b, c, d = (cluster[n] for n in "abcd")
    checks: list[Check] = []
    try:
        greet(d, a, a.status())
        checks.append((True, "baseline: D greets A while A has no rooms"))
    except DaemonError as error:
        return [(False, f"baseline greet failed: {error}")]
    log = make_room(cluster)
    same = wait_for(lambda: converged([a, b, c], log), CONVERGE_WAIT_S)
    checks.append((same is not None, "A, B and C show one log head and hello closed"))
    if same is None:
        return checks
    checks += _refused_checks(cluster)
    c.stop()
    posted = [
        call(a, "/sync/test/post", {"room": log.room, "text": f"line {i}"}, console=True)
        for i in range(3)
    ]
    hashes = [p["hash"] for p in posted if p]
    checks.append((len(hashes) == 3, "A posts three chat lines through the console"))
    seen_by_b = wait_for(lambda: _held(b, log.room, hashes), CONVERGE_WAIT_S)
    checks.append((seen_by_b is not None, "B holds all three items with their fields (C was off)"))
    if seen_by_b is None or len(hashes) != 3:
        return checks
    return checks + _catch_up_checks(cluster, log, hashes)
