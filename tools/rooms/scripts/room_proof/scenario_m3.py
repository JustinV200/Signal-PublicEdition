"""Scenario m3: three installs greet each other in a ring (A to B, B to C, C to A).

Re-runs the M3 hello checks on a cluster: the greeted side's verified display name and
fingerprint, and the greeter showing up verified in the peer's seen peers. Path and key exchange
are covered by two_installs.py, so they aren't repeated here.
"""

from installs import Check, Cluster
from two_installs import greet

from signal_rooms.daemon.client import DaemonError

INSTALLS = ("a", "b", "c")
RING = (("a", "b"), ("b", "c"), ("c", "a"))


def greet_pair(cluster: Cluster, greeter: str, peer: str) -> list[Check]:
    """`greeter` greets `peer` by node id; the checks for that one link."""
    a, b = cluster[greeter], cluster[peer]
    label = f"{greeter}->{peer}"
    b_status = b.status()
    try:
        reply = greet(a, b, b_status)
    except DaemonError as error:
        return [(False, f"{label} hello failed: {error}")]
    seen = [p for p in b.client.peers()["peers"] if p["node_id"] == a.node_id]
    return [
        (reply["peer"]["display_name"] == f"Proof {peer.upper()}", f"{label} verified name"),
        (reply["peer"]["fingerprint"] == b_status["fingerprint"], f"{label} fingerprint is own"),
        (bool(seen) and seen[0]["verified"], f"{peer} lists {greeter} as verified"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The ring of greetings plus a check that the installs are really separate."""
    installs = [cluster[name] for name in INSTALLS]
    fingerprints = {i.status()["fingerprint"] for i in installs}
    separate = (
        len({i.node_id for i in installs}) == len(installs)
        and len(fingerprints) == len(installs)
        and len({i.state_dir for i in installs}) == len(installs)
        and len({i.rooms_home for i in installs}) == len(installs)
    )
    checks: list[Check] = [(separate, "three distinct node ids, fingerprints, state dirs, homes")]
    for greeter, peer in RING:
        checks += greet_pair(cluster, greeter, peer)
    return checks
