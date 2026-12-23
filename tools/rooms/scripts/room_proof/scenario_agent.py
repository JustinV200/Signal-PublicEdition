"""Scenario agent: the room agent on three installs, each with its own stub sessions daemon.

A owns the room, B is a manager, C a member. Each ask is answered from the runner's own PC;
Compact and Clear reach everyone; a payer setting moves asks to B only once B agrees, and B's
full auto never applies to C's ask; a restart during a run gives one reply from one run; a late
turn-on is refused; A's agent asks B's PC for help, which runs with only B's picked tool; A's
agent asks C, who asked, a question and uses the answer; A stops its own run; in a read-only
room nothing can write or run commands.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, make_room  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import load_identity, path_on, read_text, room_folder, run_cli  # noqa: E402
from sessions_env import isolated_sessions  # noqa: E402

from signal_rooms.agent.port import ids  # noqa: E402
from signal_rooms.agent.runner import STOPPED  # noqa: E402
from signal_rooms.daemon.client import DaemonError  # noqa: E402
from signal_rooms.paths import REPO_ROOT  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
ANSWER_WAIT_S = 180  # the first ask also starts the sessions daemon
SEEN_WAIT_S = 60
STUB_DELAY_S = 15  # long enough for a stop to land while the run is still going
CHANGED = "Your choices for this room changed. Look again."


def _until(probe, seconds: float):
    """`wait_for` that also waits out False and empty answers, not only None."""
    return wait_for(lambda: probe() or None, seconds)


def _attempt(install: Install, path: str, body: dict) -> dict:
    """The console's reply, or {"refused": words}."""
    try:
        return install.console.call(path, body, 40)
    except DaemonError as error:
        return {"refused": str(error)}


def _thread(install: Install, room: str, which: str = "agent") -> list[dict]:
    reply = call(install, "/chat/list", {"room": room, "thread": which, "limit": 200})
    return reply["messages"] if reply else []


def _status(install: Install, room: str) -> dict:
    return call(install, "/agent/status", {"room": room}) or {"asks": []}


def _ask(install: Install, room: str, text: str) -> str | None:
    """The ask's hash, retrying while the room settles."""

    def sent() -> str | None:
        return _attempt(install, "/agent/ask", {"room": room, "text": text}).get("hash")

    return _until(sent, SEEN_WAIT_S)


def _replies(install: Install, room: str, ask: str | None) -> list[dict]:
    return [m for m in _thread(install, room) if m["kind"] == "reply" and m["ask"] == ask]


def _answer(install: Install, room: str, ask: str | None) -> dict | None:
    """The first reply to `ask` as `install` sees it."""
    if ask is None:
        return None
    found = _until(lambda: _replies(install, room, ask), ANSWER_WAIT_S)
    return found[0] if found else None


def _running(install: Install, room: str, ask: str | None) -> str | None:
    """The run id while `ask`'s run is live on the install."""

    def run_id() -> str | None:
        asks = _status(install, room)["asks"]
        return next((a["run"] for a in asks if a["ask"] == ask and a["run"]), None)

    return _until(run_id, SEEN_WAIT_S) if ask else None


def _run_state(install: Install, room: str, run: str) -> str:
    """What the install's sessions daemon says about the run."""
    asked = json.dumps({"run": run, "room": room}).encode()
    done = run_cli(install, "sessions", ["room-run", "result"], asked, 60)
    return json.loads(done.stdout)["state"] if done.returncode == 0 else "no answer"


def _run_count(install: Install) -> int:
    """The runs of asks, once none is still going. The notes worker's read-only runs come when
    they are due (a restart can make one due), so they don't count: only for a room above
    read-only."""
    runs = path_on(install, install.extra_env["SESSIONS_STATE_DIR"]) / "room_runs"

    def settled() -> list[str] | None:
        records = [read_text(path) for path in runs.glob("*.json")]
        return None if any('"working"' in record for record in records) else records

    records = _until(settled, SEEN_WAIT_S) or []
    return sum("(mode read_only_agent)" not in record for record in records)


def _own_asks(cluster: Cluster, room: str, keys: dict[str, str]) -> list[Check]:
    checks: list[Check] = []
    for name in "abc":
        reply = _answer(cluster[name], room, _ask(cluster[name], room, f"ask from {name}"))
        ok = bool(reply) and reply["author"] == keys[name] and f"ask from {name}" in reply["text"]
        checks.append((ok, f"{name}'s ask is answered from {name}'s own PC"))

    def same() -> bool:
        seen = [[m["hash"] for m in _thread(cluster[n], room)] for n in "abc"]
        return len(seen[0]) == 6 and seen[0] == seen[1] == seen[2]

    checks.append((bool(_until(same, SEEN_WAIT_S)), "all three see the same agent thread"))
    return checks


def _compact_and_clear(cluster: Cluster, room: str) -> list[Check]:
    a, b, c = (cluster[n] for n in "abc")
    compacted = "hash" in _attempt(b, "/agent/compact", {"room": room})

    def noted() -> bool:
        seen = [_status(i, room).get("last_compact") for i in (a, b, c)]
        return bool(seen[0]) and seen[0] == seen[1] == seen[2]

    checks = [(compacted and bool(_until(noted, SEEN_WAIT_S)), "B compacts and all see it")]
    refused = _attempt(c, "/agent/clear", {"room": room, "confirm": True})
    checks.append(("refused" in refused, f"C's Clear is refused ({refused.get('refused')})"))
    run = _running(a, room, _ask(a, room, "cleared while running"))
    cleared = "entry" in _attempt(a, "/agent/clear", {"room": room, "confirm": True})
    stopped = run and _until(lambda: _run_state(a, room, run) == "stopped", SEEN_WAIT_S)
    checks.append((cleared and bool(stopped), "A clears during a run and the run stops"))
    empty = _until(lambda: all(not _thread(i, room) for i in (a, b, c)), SEEN_WAIT_S)
    checks.append((bool(empty), "the agent thread is empty on all three"))
    folder = room_folder(a, room) / "log" / "archive"

    def archived() -> bool:
        return any("ask from a" in read_text(p) for p in folder.glob("agent-*.md"))

    checks.append((bool(_until(archived, SEEN_WAIT_S)), "the archive holds the old text"))
    note = any(m["kind"] == "clear" for m in _thread(b, room, "chat"))
    checks.append((note, "the chat shows the Clear note"))
    return checks


def _set_payer(a: Install, room: str, runs_on: str, member: str | None) -> bool:
    value = {"runs_on": runs_on, "member": member, "include": [], "exclude": []}
    return "entry" in _attempt(a, "/admin/setting", {"room": room, "key": "payer", "value": value})


def _turn(install: Install, room: str, **change) -> dict:
    """Change the install's choices with the rev it now shows."""
    rev = (call(install, "/agent/access", {"room": room}) or {}).get("rev")
    return _attempt(install, "/agent/access/set", {"room": room, **change, "was": rev})


def _payer(cluster: Cluster, room: str, keys: dict[str, str]) -> list[Check]:
    a, b, c = (cluster[n] for n in "abc")
    checks = [(_set_payer(a, room, "member", keys["b"]), "A makes B the payer")]
    _until(lambda: _status(c, room).get("runners") == [keys["b"]], SEEN_WAIT_S)
    before = len(_thread(c, room))
    refused = _attempt(c, "/agent/ask", {"room": room, "text": "before B agreed"})
    checks.append(
        ("refused" in refused and len(_thread(c, room)) == before, "C's ask is refused unposted")
    )
    _turn(b, room, contribute=True)
    _turn(b, room, room_full_auto=True)
    theirs = _ask(c, room, "from C to B")
    run = _running(b, room, theirs)
    # The row says running a moment before sessions has taken the start.
    known = run and _until(lambda: _run_state(b, room, run) in ("working", "done"), SEEN_WAIT_S)
    checks.append((bool(known), "B's status shows the run id its sessions daemon knows"))
    reply = _answer(c, room, theirs)
    ok = bool(reply) and reply["author"] == keys["b"] and "Write: refused" in reply["text"]
    checks.append((ok, "it runs on B, without B's full auto"))
    mine = _answer(b, room, _ask(b, room, "B's own"))
    checks.append((bool(mine) and "Write: allowed" in mine["text"], "B's own ask has full auto"))
    rev = (call(b, "/agent/access", {"room": room}) or {}).get("rev")
    _turn(b, room, room_full_auto=False)
    late = {"room": room, "room_full_auto": True, "was": rev}
    words = _attempt(b, "/agent/access/set", late).get("refused", "")
    off = (call(b, "/agent/access", {"room": room}) or {}).get("room_full_auto") is False
    checks.append((CHANGED in words and off, "a late turn-on is refused and it stays off"))
    return checks


def _ask_for_help(cluster: Cluster, room: str, keys: dict[str, str]) -> list[Check]:
    a, b = cluster["a"], cluster["b"]
    _set_payer(a, room, "asker", None)
    _until(lambda: _status(a, room).get("runners") == [keys["a"]], SEEN_WAIT_S)
    _turn(b, room, tool_picks=["Write"])
    block = json.dumps({"to": ids(keys.values())[keys["b"]], "text": "help me"})
    # The stub answers A's first run with this text, and its second with what came back.
    reply = _answer(a, room, _ask(a, room, f"stub say: Asking.\n```signal-request\n{block}\n```"))
    ok = bool(reply) and reply["author"] == keys["a"] and "Write: allowed" in reply["text"]
    _turn(b, room, tool_picks=[])
    return [(ok, "B runs A's request with its picked tool and the result is in A's reply")]


def _question(cluster: Cluster, room: str, keys: dict[str, str]) -> list[Check]:
    a, c = cluster["a"], cluster["c"]
    _set_payer(a, room, "owner", None)
    _until(lambda: _status(c, room).get("runners") == [keys["a"]], SEEN_WAIT_S)
    project = str(REPO_ROOT / "tools" / "sessions")
    script = str(Path(__file__).with_name("answer_question.py"))
    command = ["uv", "run", "--project", project, "--frozen", "--no-sync", "python", script, "Blue"]
    # C's console: it must listen before the question is asked.
    console = subprocess.Popen(command, env=c.env(), stdout=subprocess.PIPE, text=True)
    try:
        ready = console.stdout.readline().strip() == "ready"
        # Without the listener the question would open a real desktop dialog, so don't ask.
        ask = _ask(c, room, "stub ask: Which colour?|Red|Blue") if ready else None
        reply = _answer(c, room, ask)
    finally:
        console.kill()  # done already, unless the question never came
        event = console.communicate()[0]
    shown = ids(keys.values())[keys["a"]] in event and "Which colour?" in event
    used = bool(reply) and reply["author"] == keys["a"] and "Blue" in reply["text"]
    return [(ready and shown and used, "A's agent asks C and C's answer is in the reply")]


def _stop(cluster: Cluster, room: str, keys: dict[str, str]) -> list[Check]:
    a = cluster["a"]
    _set_payer(a, room, "asker", None)
    _until(lambda: _status(a, room).get("runners") == [keys["a"]], SEEN_WAIT_S)
    ask = _ask(a, room, "stopped while running")
    run = _running(a, room, ask)
    stopped = _attempt(a, "/agent/stop", {"room": room, "ask": ask}).get("stopped") == [ask]
    reply = _answer(a, room, ask)
    said = bool(reply) and reply["text"] == STOPPED
    ended = run and _until(lambda: _run_state(a, room, run) == "stopped", SEEN_WAIT_S)
    once = len(_replies(a, room, ask)) == 1
    return [(stopped and said and once and bool(ended), "A stops its own run and it says so")]


def _restart_and_read_only(cluster: Cluster, room: str, keys: dict[str, str]) -> list[Check]:
    a = cluster["a"]
    _set_payer(a, room, "asker", None)
    _until(lambda: _status(a, room).get("runners") == [keys["a"]], SEEN_WAIT_S)
    before = _run_count(a)
    ask = _ask(a, room, "across a restart")
    running = _running(a, room, ask)
    a.stop()
    a.start(cluster.options.relay_only)
    reply = _answer(a, room, ask)
    once = len(_replies(a, room, ask)) == 1 and _run_count(a) - before == 1
    checks = [(bool(running and reply) and once, "a restart during a run: one reply, one run")]
    lowered = "entry" in _attempt(a, "/admin/mode", {"room": room, "mode": "read_only_agent"})
    reply = _answer(a, room, _ask(a, room, "read only now"))
    ok = bool(reply) and "Write: refused, Shell: refused" in reply["text"]
    checks.append((lowered and ok, "a read-only room can't write or run commands"))
    return checks


def run(cluster: Cluster) -> list[Check]:
    """The checks, in the order of the description."""
    keys = {n: load_identity(cluster[n].state_dir).identity_public_key for n in "abc"}
    with isolated_sessions(cluster, "abc", STUB_DELAY_S):
        log = make_room(cluster, "full_trust", "abc")
        members = [cluster[n] for n in "abc"]
        if not _until(lambda: converged(members, log), CONVERGE_WAIT_S):
            return [(False, "A, B and C show one log head")]
        promoted = "entry" in _attempt(
            members[0], "/admin/promote", {"room": log.room, "member": keys["b"]}
        )
        checks: list[Check] = [(promoted, "A makes B a manager")]
        checks += _own_asks(cluster, log.room, keys)
        checks += _compact_and_clear(cluster, log.room)
        checks += _payer(cluster, log.room, keys)
        checks += _ask_for_help(cluster, log.room, keys)
        checks += _question(cluster, log.room, keys)
        checks += _stop(cluster, log.room, keys)
        checks += _restart_and_read_only(cluster, log.room, keys)
        return checks
