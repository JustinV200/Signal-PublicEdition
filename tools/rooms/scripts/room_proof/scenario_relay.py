"""Scenario relay: C relays for its room, and A and B talk to each other through it.

A, B and C are members of one room. C is an ordinary install. A and B start relay-only (no IP
paths) with a dead relay list, and have never run any other way: they publish no address anyone
can dial. Each still reaches C through C's public relay, but A and B have no way to each other.
Once C turns its member relay on (loopback, test signing) they link and pull from each other,
and once C switches it off the link is gone for good. So that traffic ran through C's relay.
Then C turns it on again and A kicks B: C's relay drops B, and B gets nothing sent afterwards.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))


from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import key_of  # noqa: E402
from member_room import call, converged, make_room, room_status  # noqa: E402
from proof_install import Install  # noqa: E402

from signal_rooms.daemon.api.signing_gate import TEST_SIGNING_MARKER  # noqa: E402
from signal_rooms.relays import RelayConfig  # noqa: E402
from signal_rooms.sidecar import HttpSidecarLink, SidecarError  # noqa: E402

INSTALLS = ("c",)  # A and B are made here, so they never run with a public relay
EXTRA_ENV = {"SIGNAL_ROOMS_RELAY_LOOPBACK": "1"}
DEAD_RELAYS = RelayConfig("custom", ("https://127.0.0.1:9",))
# Generous: on a loaded PC a daemon takes over 10 s to start.
STARTED_WAIT_S = 90
CONVERGE_WAIT_S = 120
NO_PATH_S = 40  # more than one sync cycle
RUNNING_WAIT_S = 20
OFFER_WAIT_S = 150
ONLINE_WAIT_S = 120
CHAT_WAIT_S = 60
OFF_WAIT_S = 60
LOST_WAIT_S = 120
STAYS_OFF_S = 45
STAYS_OUT_S = 20  # how long the restarted relay is watched for the kicked member
DROPPED_WAIT_S = 10  # from C holding the kick to its relay having dropped B


def _relay(install: Install, room: str) -> dict:
    """The install's /member_relay/show, or {} while it can't answer."""
    return call(install, "/member_relay/show", {"room": room}) or {}


def _set(install: Install, room: str, on: bool) -> dict | None:
    """The console's switch. Test signing lets the CLI token use it too, so that refusal is
    checked in tests/daemon/test_member_relay_routes.py, not here."""
    return call(install, "/member_relay/set", {"room": room, "on": on}, console=True)


def _until(install: Install, room: str, ready, wait_s: float) -> dict | None:
    """The first /member_relay/show that `ready` accepts, or None."""

    def probe() -> dict | None:
        shown = _relay(install, room)
        return shown if shown and ready(shown) else None

    return wait_for(probe, wait_s)


def _sees_online(install: Install, room: str, other: Install) -> bool | None:
    status = room_status(install, room)
    peers = {p["node"]: p for p in status["row"]["peers"]} if status else {}
    return True if peers.get(other.node_id, {}).get("online") else None


def _sidecar(install: Install) -> HttpSidecarLink:
    """A client for the install's running sidecar (raises when there is no state file)."""
    state = json.loads((install.state_dir / "sidecar.json").read_text(encoding="utf-8"))
    return HttpSidecarLink(state["port"], state["token"])


def _linked(install: Install, other: Install) -> bool | None:
    """Whether the install's sidecar holds a link to `other` (None: it can't say)."""
    try:
        links = _sidecar(install).links()
    except (OSError, ValueError, KeyError, SidecarError):
        return None
    return any(link["node_id"] == other.node_id for link in links)


def _relay_row(install: Install, room: str) -> dict | None:
    """The sidecar's own row for the room's relay: `members` admitted and the node ids in
    `clients`. None while it isn't running or the sidecar can't say."""
    try:
        rows = _sidecar(install).relay_list()
    except (OSError, ValueError, KeyError, SidecarError):
        return None
    return next((row for row in rows if row["room_id"] == room), None)


def _pulled(install: Install, room: str, other: Install) -> float | None:
    """When the install last pulled the room from `other` itself, or None."""
    status = room_status(install, room)
    peers = {p["node"]: p for p in status["row"]["peers"]} if status else {}
    return peers.get(other.node_id, {}).get("last_pull_ok")


def _post(install: Install, room: str, text: str) -> str | None:
    reply = call(install, "/sync/test/post", {"room": room, "text": text}, console=True)
    return reply["hash"] if reply else None


def _holds(install: Install, room: str, item: str) -> bool | None:
    reply = call(install, "/sync/has", {"room": room, "hashes": [item]})
    return True if reply and reply["with_fields"] == [item] else None


def _make_walled(cluster: Cluster, name: str) -> None:
    """Add a test-signing install on the dead relay list; `cluster.close` stops it too."""
    state = cluster.root / name / "state"
    state.mkdir(parents=True)
    (state / TEST_SIGNING_MARKER).write_text("proof install", encoding="utf-8")
    cluster.installs[name] = Install.create(
        state,
        f"Proof {name.upper()}",
        rooms_home=cluster.root / name / "home",
        relays=DEAD_RELAYS,
        extra_env=cluster["c"].extra_env,
    )


def _without_the_relay(cluster: Cluster, room: str) -> list[Check]:
    """A and B each reach C, and not each other."""
    a, b, c = (cluster[n] for n in "abc")
    both = wait_for(lambda: _linked(a, c) and _linked(b, c) or None, ONLINE_WAIT_S)
    met = wait_for(lambda: _linked(a, b) or _linked(b, a) or None, NO_PATH_S)
    return [
        (bool(both), "A and B each reach C"),
        (
            met is None and _pulled(a, room, b) is None and _pulled(b, room, a) is None,
            "A and B can't reach each other without C's relay",
        ),
    ]


def _turn_on(c: Install, room: str) -> list[Check]:
    off = _relay(c, room)
    unknown = _set(c, "00" * 32, True)
    _set(c, room, True)
    shown = _until(c, room, lambda s: s["running"], RUNNING_WAIT_S)
    return [
        (off.get("on") is False and off.get("running") is False, "C's relay is off by default"),
        (unknown is None, "turning on a room C isn't in is refused"),
        (bool(shown and shown["url"].startswith("https://127.0.0.1:")), "C's relay is running"),
    ]


def _through_the_relay(cluster: Cluster, room: str) -> list[Check]:
    """A and B reach each other, pull from each other and chat through C's relay."""
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    linked = wait_for(lambda: _linked(a, b) and _linked(b, a) or None, ONLINE_WAIT_S)
    checks = [(bool(linked), "A and B link once C's relay is on")]
    both = wait_for(lambda: _sees_online(a, room, b) and _sees_online(b, room, a), ONLINE_WAIT_S)
    checks.append((bool(both), "A and B see each other online"))
    pulled = wait_for(lambda: _pulled(a, room, b) and _pulled(b, room, a) or None, ONLINE_WAIT_S)
    checks.append((bool(pulled), "A and B pull from each other over that link"))
    line = _post(a, room, "through the member relay")
    got = line and wait_for(lambda: _holds(b, room, line), CHAT_WAIT_S)
    checks.append((bool(got), "B holds A's chat line"))
    shown = _relay(c, room)
    used = shown.get("clients", 0) >= 2 and shown.get("reached") is True
    checks.append((used, "C's relay shows at least 2 clients and was reached"))
    return checks


def _switched_off(cluster: Cluster, room: str) -> list[Check]:
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    _set(c, room, False)
    off = _until(c, room, lambda s: not s["running"], OFF_WAIT_S)

    def gone() -> bool | None:
        return (_linked(a, b) is False and _linked(b, a) is False) or None

    dropped = wait_for(gone, LOST_WAIT_S)
    time.sleep(STAYS_OFF_S)
    return [
        (off is not None, "C switches its relay off"),
        (bool(dropped), "A and B's link through C's relay is gone"),
        (gone() is True, "and it doesn't come back"),
    ]


def _logged(install: Install, room: str, entry: str) -> bool | None:
    """Whether the install's log holds `entry`."""
    reply = call(install, "/admin/log", {"room": room, "limit": 500})
    return True if reply and any(row["hash"] == entry for row in reply["rows"]) else None


def _stays_off(c: Install, room: str, b: Install) -> bool:
    """Over STAYS_OUT_S of a running relay, it admits two and never has B connected."""
    rows = []
    for _ in range(STAYS_OUT_S):
        rows.append(_relay_row(c, room))
        time.sleep(1)
    seen = [row for row in rows if row]
    # A few unanswered asks are fine; a relay that mostly isn't there proves nothing.
    return len(seen) > STAYS_OUT_S // 2 and all(
        row["members"] == 2 and b.node_id not in row["clients"] for row in seen
    )


def _kicked(cluster: Cluster, room: str) -> list[Check]:
    """With the relay on again, A kicks B, who is connected through it."""
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    _set(c, room, True)
    linked = wait_for(lambda: _linked(a, b) and _linked(b, a) or None, OFFER_WAIT_S)
    on = wait_for(
        lambda: b.node_id in (_relay_row(c, room) or {}).get("clients", []) or None,
        RUNNING_WAIT_S,
    )
    if not (linked and on):
        return [(False, "B is connected through C's relay again")]
    kicked = call(a, "/admin/kick", {"room": room, "member": key_of(b)}, console=True)
    held = kicked and wait_for(lambda: _logged(c, room, kicked["entry"]), CONVERGE_WAIT_S)
    if not held:
        return [(False, "C holds A's kick of B")]

    def without_b() -> bool | None:
        row = _relay_row(c, room)
        return (row and b.node_id not in row["clients"]) or None

    dropped = wait_for(without_b, DROPPED_WAIT_S)
    line = _post(a, room, "after the kick")
    got = line and wait_for(lambda: _holds(b, room, line), NO_PATH_S)
    # A daemon that is down holds nothing either.
    alive = call(b, "/sync/status", {}) is not None
    return [
        (bool(dropped), "C's relay drops B within 10 s of the kick"),
        (bool(line) and alive and not got, "a line sent after the kick never reaches B"),
        (_stays_off(c, room, b), "and B doesn't get back on the relay"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The relay checks, in the order of the scenario description."""
    for name in "ab":
        _make_walled(cluster, name)
    # Everyone holds the whole log: A and B can't learn about C from each other.
    log = make_room(cluster, full="abc")
    a, b, c = (cluster[n] for n in "abc")
    for install in (a, b):
        install.start(relay_only=True)
    started = all(wait_for(lambda i=i: call(i, "/sync/status", {}), STARTED_WAIT_S) for i in (a, b))
    same = started and wait_for(lambda: converged([a, b, c], log), CONVERGE_WAIT_S)
    checks: list[Check] = [(bool(same), "A, B and C show one log head")]
    if not same:
        return checks
    checks += _without_the_relay(cluster, log.room)
    if all(passed for passed, _ in checks):
        checks += _turn_on(c, log.room)
    if not all(passed for passed, _ in checks):
        return checks
    offered = [
        _until(install, log.room, lambda s: s["offers"] == 1, OFFER_WAIT_S) for install in (a, b)
    ]
    checks.append((all(offered), "A and B hold C's offer"))
    if not all(offered):
        return checks
    checks += _through_the_relay(cluster, log.room)
    checks += _switched_off(cluster, log.room)
    return checks + _kicked(cluster, log.room)
