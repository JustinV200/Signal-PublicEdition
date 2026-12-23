"""Scenario share: A's agent shares a file from a linked clone, and only what A allows leaves.

A owns a Full trust room with B (and C). A links a clone. With `on`, A's CLI shares `build.log`:
B gets the same bytes under `shared/<A>/` and both feeds show one `file_shared` naming the agent;
`.env` and an ignored `run.trace` are refused. With `ask`, a share waits, B has nothing, and after
the console's yes B has it. With `off`, sharing is refused. That the CLI token can't answer is not
checked here: proof installs sign in test mode, which lets it through
(tests/daemon/test_share_routes.py).
"""

import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.wip_repos import make_remote  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, make_room  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import clone_for, room_folder, run_cli  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
ARRIVE_WAIT_S = 60
SETTLE_S = 6  # three collector ticks, to catch a second event
CLI_TIMEOUT_S = 150
AGENT = "proof-agent"
_FRAME = re.compile(r"<untrusted_room_content>(.*)</untrusted_room_content>", re.DOTALL)


def _cli(install: Install, *args: str) -> dict | None:
    """Run `rooms share ...` on the install; the reply, or None when it was refused."""
    done = run_cli(install, "rooms", ["share", *args], timeout_s=CLI_TIMEOUT_S)
    framed = _FRAME.search(done.stdout)
    if done.returncode or not framed:
        print(f"share {args[0]} said: {done.stderr.strip()[-300:]}")
        return None
    return json.loads(framed[1])


def _send(install: Install, room: str, path: Path) -> dict | None:
    return _cli(install, "send", "--room", room, "--agent", AGENT, str(path))


def _arrived(install: Install, room: str, rel: str, data: bytes) -> bool:
    """True once the install's room folder holds `data` at `rel`."""
    path = room_folder(install, room) / rel
    want = hashlib.sha256(data).hexdigest()

    def look() -> bool | None:
        try:
            return True if hashlib.sha256(path.read_bytes()).hexdigest() == want else None
        except OSError:
            return None

    return wait_for(look, ARRIVE_WAIT_S) is not None


def _events(install: Install) -> list[dict]:
    reply = call(install, "/events/list", {"kinds": ["file_shared"]})
    return (reply or {}).get("events", [])


def _on_checks(cluster: Cluster, room: str, clone: Path) -> list[Check]:
    """`on`: the file goes, refused files don't."""
    a, b = cluster["a"], cluster["b"]
    call(a, "/code/share/setting", {"room": room, "file_sharing": "on"}, True)
    data = b"build ok\n" * 100
    (clone / "build.log").write_bytes(data)
    reply = _send(a, room, clone / "build.log")
    shared = bool(reply) and reply["state"] == "shared" and reply["path"].startswith("shared/")
    checks = [(shared, "with on, A's CLI shares build.log")]
    if not shared:
        return checks
    checks.append(
        (_arrived(b, room, reply["path"], data), "B has the same bytes under shared/<A>/")
    )
    for name, install in (("A", a), ("B", b)):
        wait_for(lambda i=install: _events(i) or None, ARRIVE_WAIT_S)
        time.sleep(SETTLE_S)
        seen = _events(install)
        one = len(seen) == 1 and seen[0]["data"].get("agent") == AGENT
        checks.append((one, f"{name}'s feed has one file_shared naming the agent"))
    (clone / ".gitignore").write_text("*.trace\n")
    (clone / "run.trace").write_text("secret\n")
    for name in (".env", "run.trace"):
        checks.append((_send(a, room, clone / name) is None, f"{name} is refused"))
    return checks


def _ask_checks(cluster: Cluster, room: str, clone: Path) -> list[Check]:
    """`ask` waits for the console; `off` refuses."""
    a, b = cluster["a"], cluster["b"]
    call(a, "/code/share/setting", {"room": room, "file_sharing": "ask"}, True)
    data = b"second result\n" * 50
    (clone / "result.txt").write_bytes(data)
    reply = _send(a, room, clone / "result.txt")
    if not reply or reply["state"] != "waiting":
        return [(False, f"with ask, the share waits (got {reply})")]
    pending = _cli(a, "pending", "--room", room) or {}
    listed = [p for p in pending.get("pending", []) if p["id"] == reply["id"]]
    checks = [(bool(listed), "with ask, the share waits and is listed")]
    if not listed:
        return checks
    who = {"room": room, "id": reply["id"]}
    shown = call(a, "/code/share/content", {**who, "offset": 0, "length": 524288}, True) or {}
    answer = {**who, "allow": True, "sha256": shown.get("sha256", "")}
    time.sleep(SETTLE_S)
    folder = room_folder(b, room)
    early = any(data == p.read_bytes() for p in folder.rglob("result-*.txt"))
    checks.append((not early, "B has nothing before the yes"))
    done = call(a, "/code/share/answer", answer, True)
    yes = bool(done) and done["state"] == "shared"
    checks.append(
        (yes and _arrived(b, room, done["path"], data), "after the console's yes B has it")
    )
    call(a, "/code/share/setting", {"room": room, "file_sharing": "off"}, True)
    checks.append((_send(a, room, clone / "result.txt") is None, "with off, sharing is refused"))
    return checks


def run(cluster: Cluster) -> list[Check]:
    """Build the room, link A's clone, then the `on` checks and the `ask` and `off` checks."""
    log = make_room(cluster)
    members = [cluster[n] for n in "abc"]
    same = wait_for(lambda: converged(members, log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C show one log head and hello closed")]
    if same is None:
        return checks
    root = cluster.root / "git"
    root.mkdir(parents=True, exist_ok=True)
    clone = clone_for(cluster, "a", root, make_remote(root), "a-clone")
    linked = call(
        cluster["a"], "/code/repos/link", {"room": log.room, "path": str(clone.path)}, True
    )
    checks.append((bool(linked), "A links its clone"))
    if linked:
        checks += _on_checks(cluster, log.room, clone.path)
        checks += _ask_checks(cluster, log.room, clone.path)
    return checks
