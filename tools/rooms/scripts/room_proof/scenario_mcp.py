"""Scenario mcp: A's rooms MCP tools against three live daemons.

A owns a Full trust room with B and C; A and B link clones of one remote. A's server runs in
process, pointed at A's state folder. `room_list` shows B online and A's clone; A's
`intent_start` under B's `src/` intent names B, and B hears an overlap; `share_file` delivers a
log to B and refuses `.env`; `wip_peers` gives B's work as a ref A's clone can read; after
`intent_end` B no longer overlaps A. `ask_member_agent` is covered by scenario_ask.
"""

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.wip_repos import Clone, git, make_remote  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import key_of  # noqa: E402
from mcp import Client  # noqa: E402
from member_room import call, converged, make_room  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import clone_for, room_folder  # noqa: E402

from signal_rooms.mcp import build_server  # noqa: E402

INSTALLS = ("a", "b", "c")
WAIT_S = 90
WIP_WAIT_S = 210  # one 3 minute snapshot cycle and some
SETTLE_S = 6  # three collector ticks: B takes its event baseline
LOG = b"build ok\n" * 100


def _tool(server, name: str, **arguments) -> dict | None:
    """One tool call; the framed data, or None (printed) when the tool refused."""

    async def go():
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    result = asyncio.run(go())
    text = "".join(block.text for block in result.content)
    if result.is_error:
        print(f"{name} said: {text[-300:]}")
        return None
    return json.loads(text.split("<untrusted_room_content>")[1].split("</untrusted_")[0])


def _clones(cluster: Cluster, room: str) -> dict[str, Clone] | None:
    """A clone of one remote per member a and b, linked through the console."""
    root = cluster.root / "git"
    root.mkdir(parents=True, exist_ok=True)
    remote = make_remote(root)
    clones = {n: clone_for(cluster, n, root, remote, f"{n}-clone") for n in "ab"}
    for name, clone in clones.items():
        body = {"room": room, "path": str(clone.path)}
        if not call(cluster[name], "/code/repos/link", body, True):
            return None
    return clones


def _intent(install: Install, clone: Clone, task: str) -> dict | None:
    """This install's intent on `src/` over its own route; the room's row."""
    body = {"path": str(clone.path), "paths": ["src/"], "task": task}
    reply = call(install, "/code/intent/start", body)
    return reply["intents"][0] if reply else None


def _list_checks(server, room: str, b_key: str, clone: Path) -> list[Check]:
    def online() -> bool | None:
        rooms = (_tool(server, "room_list") or {}).get("rooms", [])
        mine = next((r for r in rooms if r["id"] == room), None)
        if not mine or not mine["members"] or not mine["repos"]:
            return None
        there = any(m["key"] == b_key and m["online"] for m in mine["members"])
        linked = any(Path(r["path"]).resolve() == clone.resolve() for r in mine["repos"])
        return True if there and linked else None

    return [(bool(wait_for(online, WAIT_S)), "room_list shows B online and A's clone")]


def _intent_checks(cluster: Cluster, server, clones: dict[str, Clone]) -> tuple[list, str | None]:
    """B announces `src/`, then A a file in it; the checks and A's intent hash."""
    a, b = cluster["a"], cluster["b"]
    theirs = _intent(b, clones["b"], "B's work")
    if not theirs:
        return [(False, "B announces src/")], None
    b_key = key_of(b)

    def overlap() -> dict | None:
        reply = _tool(
            server,
            "intent_start",
            path=str(clones["a"].path),
            paths=["src/app.py"],
            task="A's work",
        )
        row = reply["intents"][0] if reply else None
        return row if row and any(o["member"] == b_key for o in row["overlaps"]) else None

    mine = wait_for(overlap, WAIT_S)

    def heard() -> bool | None:
        events = (call(b, "/events/list", {"kinds": ["overlap"]}) or {}).get("events", [])
        return True if any(e["who"] == key_of(a) for e in events) else None

    checks = [
        (mine is not None, "A's intent_start names B's intent as an overlap"),
        (bool(wait_for(heard, WAIT_S)), "B gets an `overlap` event naming A"),
    ]
    return checks, mine and mine["intent"]


def _share_checks(cluster: Cluster, server, room: str, clone: Path) -> list[Check]:
    a, b = cluster["a"], cluster["b"]
    call(a, "/code/share/setting", {"room": room, "file_sharing": "on"}, True)
    (clone / "build.log").write_bytes(LOG)
    reply = _tool(server, "share_file", room=room, path=str(clone / "build.log"))
    sent = bool(reply) and reply["state"] == "shared" and reply["path"].startswith("shared/")

    def arrived() -> bool | None:
        path = room_folder(b, room) / reply["path"]
        return True if path.is_file() and path.read_bytes() == LOG else None

    refused = _tool(server, "share_file", room=room, path=str(clone / ".env")) is None
    return [
        (sent and bool(wait_for(arrived, WAIT_S)), "B gets the shared log under shared/<A>/"),
        (refused, ".env is refused"),
    ]


def _wip_checks(server, room: str, clone: Path) -> list[Check]:
    def peer() -> dict | None:
        peers = (_tool(server, "wip_peers", room=room) or {}).get("peers", [])
        return next((p for p in peers if "app.py" in (p["files"] or [])), None)

    found = wait_for(peer, WIP_WAIT_S)
    try:
        shown = git(clone, "show", f"{found['ref']}:app.py") if found else None
    except subprocess.CalledProcessError:
        shown = None
    return [(shown == "EDITED", "wip_peers gives B's ref, and git show in A's clone reads it")]


def _end_checks(cluster: Cluster, server, mine: str, clone: Clone) -> list[Check]:
    """After A ends its intent, neither install counts it."""
    a_key = key_of(cluster["a"])
    ended = _tool(server, "intent_end", intents=[mine])

    def gone() -> bool | None:
        row = _intent(cluster["b"], clone, "B's work")  # the same start: nothing new signed
        return True if row and all(o["member"] != a_key for o in row["overlaps"]) else None

    return [
        (bool(ended) and ended["ended"] == [mine], "intent_end ends A's intent"),
        (bool(wait_for(gone, WAIT_S)), "B no longer overlaps A"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The seven-tool checks, in the order of the scenario description."""
    a, b = cluster["a"], cluster["b"]
    log = make_room(cluster)
    members = [cluster[n] for n in INSTALLS]
    same = wait_for(lambda: converged(members, log), WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C show one log head and hello closed")]
    clones = _clones(cluster, log.room) if same is not None else None
    checks.append((clones is not None, "A and B link their clones"))
    if clones is None:
        return checks
    clones["b"].write("app.py", "EDITED")  # early: the snapshot cycle takes minutes
    server = build_server(a.client, a.state_dir, {})
    time.sleep(SETTLE_S)
    checks += _list_checks(server, log.room, key_of(b), clones["a"].path)
    found, mine = _intent_checks(cluster, server, clones)
    checks += found
    checks += _share_checks(cluster, server, log.room, clones["a"].path)
    checks += _wip_checks(server, log.room, clones["a"].path)
    if mine:
        checks += _end_checks(cluster, server, mine, clones["b"])
    return checks
