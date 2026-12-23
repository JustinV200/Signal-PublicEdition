"""Scenario chat: A, B and C chat in a Chat-only room; a late member catches up from another.

A owns the room with B and C as members, in the lowest mode (so chat works there). With C off,
A and B send each other lines over real iroh links, B's line mentions A. Then A goes off and C
returns: it must show the same messages in the same order, pulled from B alone. Each member's
chat.md holds the lines.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, is_online, make_room, room_status  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import get_room, read_text, room_folder  # noqa: E402

from signal_rooms.chat.labels import fingerprint_groups  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
CATCH_UP_WAIT_S = 120
ONLINE_WAIT_S = 60
SEEN_WAIT_S = 60
FILE_WAIT_S = 10
NEW_SECOND_S = 1.1  # item ts are whole seconds; lines in one second would tie on the author key


def _messages(install: Install, room: str) -> list[dict] | None:
    """The newest page of the install's chat thread, oldest first (None if the daemon is down)."""
    reply = call(install, "/chat/list", {"room": room, "limit": 200})
    return reply["messages"] if reply else None


def _sees(install: Install, room: str, item_hash: str) -> list[dict] | None:
    """The thread once it holds the message `item_hash`."""
    messages = _messages(install, room)
    return messages if messages and any(m["hash"] == item_hash for m in messages) else None


def _chat_file(install: Install, room: str) -> str:
    """The text of the install's chat.md in its room folder ("" when there is none)."""
    entry = get_room(install.state_dir, room)
    path = room_folder(install, room) / "chat.md" if entry else None
    return read_text(path) if path and path.is_file() else ""


def _file_has(install: Install, room: str, lines: list[str]) -> str | None:
    text = _chat_file(install, room)
    return text if all(line in text for line in lines) else None


def _exchange(cluster: Cluster, room: str, a_group: str) -> tuple[list[Check], list[str]]:
    """A, B, A send in turn (C is off); returns the checks and the three hashes."""
    a, b = cluster["a"], cluster["b"]
    checks: list[Check] = []
    first = call(a, "/chat/send", {"room": room, "text": "hello from A"}, console=True)
    seen = first and wait_for(lambda: _sees(b, room, first["hash"]), SEEN_WAIT_S)
    checks.append((bool(seen), "A sends through the console and B lists it"))
    time.sleep(NEW_SECOND_S)
    text = f"hi @{a_group}\nsecond line"
    second = call(b, "/chat/send", {"room": room, "text": text})
    on_a = second and wait_for(lambda: _sees(a, room, second["hash"]), SEEN_WAIT_S)
    mine = [m for m in on_a or [] if second and m["hash"] == second["hash"]]
    checks.append((bool(mine), "B sends with the CLI token (test signing) and A lists it"))
    checks.append(
        (bool(mine) and mine[0]["mentions_me"] and mine[0]["text"] == text, "A sees the @mention")
    )
    time.sleep(NEW_SECOND_S)
    third = call(a, "/chat/send", {"room": room, "text": "third from A"}, console=True)
    seen = third and wait_for(lambda: _sees(b, room, third["hash"]), SEEN_WAIT_S)
    checks.append((bool(seen), "A sends again and B lists it"))
    return checks, [m["hash"] for m in (first, second, third) if m]


def _order_checks(cluster: Cluster, room: str, hashes: list[str]) -> list[Check]:
    """A and B list the same three messages in send order; their chat.md files hold the lines."""
    a, b = cluster["a"], cluster["b"]
    lines = ["> hello from A", "> second line", "> third from A"]
    on_a = [m["hash"] for m in _messages(a, room) or []]
    on_b = [m["hash"] for m in _messages(b, room) or []]
    in_b_file = wait_for(lambda: _file_has(b, room, lines), FILE_WAIT_S)
    agent_files = [room_folder(i, room) / "agent.md" for i in (a, b)]
    return [
        (on_a == on_b == hashes and len(hashes) == 3, "A and B list [a1, b1, a2] in that order"),
        (in_b_file is not None, "B's chat.md holds the three lines, quoted"),
        (not any(p.exists() for p in agent_files), "neither A nor B has an agent.md"),
    ]


def _catch_up_checks(cluster: Cluster, room: str, hashes: list[str]) -> list[Check]:
    """A goes off, C returns and must show the same thread from B alone."""
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    a.stop()
    c.start(cluster.options.relay_only)
    online = c.wait_until(is_online, ONLINE_WAIT_S) is not None

    def same() -> list[str] | None:
        got = [m["hash"] for m in _messages(c, room) or []]
        return got if got == hashes else None

    got = wait_for(same, CATCH_UP_WAIT_S)
    lines = ["> hello from A", "> second line", "> third from A"]
    in_file = wait_for(lambda: _file_has(c, room, lines), FILE_WAIT_S)
    status = room_status(c, room)
    peers = {p["node"]: p for p in status["row"]["peers"]} if status else {}
    return [
        (online, "C is back online"),
        (got is not None, "C lists the same three messages in the same order (A was off)"),
        (in_file is not None, "C's chat.md holds the three lines"),
        (peers.get(b.node_id, {}).get("last_pull_ok") is not None, "C's last good pull was from B"),
        (peers.get(a.node_id, {}).get("last_pull_ok") is None, "C never pulled from A"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The chat checks, in the order of the scenario description."""
    a, b, c = (cluster[n] for n in "abc")
    log = make_room(cluster, mode="chat_only")
    same = wait_for(lambda: converged([a, b, c], log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C converge in a Chat-only room")]
    if same is None:
        return checks
    c.stop()
    exchange, hashes = _exchange(cluster, log.room, fingerprint_groups(log.owner.pub)[0])
    checks += exchange
    if len(hashes) != 3 or not all(ok for ok, _ in exchange):
        return checks
    return (
        checks
        + _order_checks(cluster, log.room, hashes)
        + _catch_up_checks(cluster, log.room, hashes)
    )
