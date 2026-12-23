"""Scenario events: the room event feed and the brief entries across three live installs.

A owns a Full trust room with B. B chats and mentions A, C asks to join by code, A and B announce
work on the same path, A restarts, and A kicks B. A's feed shows each once, by cursor. Brief
entries go to a file per install (SIGNAL_ROOMS_BRIEF_LOG); proof state dirs never run the real
brief. There is no intent route yet, so intents are signed while the daemons are stopped.
"""

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.sync_room import RoomLog, signer_of  # noqa: E402
from fakes.wip_repos import make_remote  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import call, fingerprint_of, key_of, pair_and_confirm  # noqa: E402
from member_room import converged, is_online  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import clone_for, get_room, is_remote, load_identity, register  # noqa: E402

from signal_rooms.chat.labels import fingerprint_groups  # noqa: E402
from signal_rooms.code.intents import start_fields  # noqa: E402
from signal_rooms.events.brief import BRIEF_LOG_ENV  # noqa: E402
from signal_rooms.sync import OpenRoom  # noqa: E402

INSTALLS = ("a", "b", "c")
WAIT_S = 90
ONLINE_WAIT_S = 60
SETTLE_S = 6  # three collector ticks, to catch a second event
CODE_LIFE_S = 3600
SHARED_PATH = "app.py"


def _restart(cluster: Cluster, install: Install) -> None:
    install.stop()
    install.start(cluster.options.relay_only)
    install.wait_until(is_online, ONLINE_WAIT_S)


def _make_room(cluster: Cluster) -> RoomLog:
    """A full-trust room owned by A with B: all of it on A, the create entry on B."""
    people = {
        n: signer_of(SimpleNamespace(identity=load_identity(cluster[n].state_dir))) for n in "ab"
    }
    log = RoomLog(people["a"], "full_trust", "Events room")
    log.join(people["b"], [people["a"]])
    for name in "ab":
        install = cluster[name]
        records = log.records() if name == "a" else log.records(1)
        register(install.state_dir, install.rooms_home, log, records)
    return log


def _feed(install: Install, since: str | None, kinds: list[str]) -> dict | None:
    body = {"kinds": kinds, **({"since": since} if since else {})}
    reply = call(install, "/events/list", body, console=False)
    return reply if isinstance(reply, dict) else None


def _exactly(install: Install, since: str, kind: str, count: int = 1) -> list[dict]:
    """The events of `kind` after `since`, once there are `count`, after settling a moment."""

    def enough() -> bool | None:
        reply = _feed(install, since, [kind])
        return True if reply and len(reply["events"]) >= count else None

    wait_for(enough, WAIT_S)
    time.sleep(SETTLE_S)
    reply = _feed(install, since, [kind])
    return reply["events"] if reply else []


def _chat(cluster: Cluster, room: str, since: str) -> list[Check]:
    """B says hello and then names A."""
    a, b = cluster["a"], cluster["b"]
    group = fingerprint_groups(key_of(a))[0]
    for text in ("hello", f"over to you @{group}"):
        time.sleep(1.1)  # item ts are whole seconds
        sent = call(b, "/chat/send", {"room": room, "text": text})
        if isinstance(sent, str):  # name a refused send, not the events it never made
            return [(False, f"B sends {text!r}: {sent}")]
    mentions = _exactly(a, since, "mention")
    messages = _exactly(a, since, "message")
    head = _feed(a, since, ["message", "mention"])
    later = _feed(a, head["cursor"], ["message", "mention"]) if head else None
    return [
        (len(messages) == 1 and messages[0]["data"]["text"] == "hello", "A gets one `message`"),
        (len(mentions) == 1 and group in mentions[0]["data"]["text"], "A gets one `mention`"),
        (bool(later) and later["events"] == [], "the next poll gives neither again"),
    ]


def _brief_lines(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _join(cluster: Cluster, room: str, since: str, brief: Path) -> list[Check]:
    """C asks to join by code; A hears it and its brief file holds it and the mention."""
    a, c = cluster["a"], cluster["c"]
    coded = call(a, "/join/codes/create", {"room": room, "expires_s": CODE_LIFE_S})
    asked = pair_and_confirm(c, coded["code"]) if isinstance(coded, dict) else None
    requests = _exactly(a, since, "join_request")

    def both() -> list[list[str]] | None:
        lines = _brief_lines(brief)
        titles = " | ".join(line[2] for line in lines)
        return lines if "join request" in titles and "mention from" in titles else None

    lines = wait_for(both, WAIT_S) or []
    return [
        (asked == room, "C pairs with A's code and asks to join"),
        (
            len(requests) == 1 and requests[0]["who"] == key_of(c),
            "A gets one `join_request` from C",
        ),
        (bool(lines), "A's brief file has the join request and the mention"),
        (bool(lines) and all("--untrusted" in line for line in lines), "all marked --untrusted"),
    ]


def announce(install: Install, room: str, repo_id: str) -> None:
    """Sign and store an intent on the shared path (the daemon must be stopped)."""
    if is_remote(install.state_dir):  # it signs on the PC that holds the key
        install.state_dir.pipe.call("announce", install.state_dir, room, repo_id)
        return
    identity = load_identity(install.state_dir)
    opened = OpenRoom(get_room(install.state_dir, room), identity.identity_public_key)
    opened.load()
    fields = start_fields(repo_id, "main", [SHARED_PATH], "change the app")
    opened.items.post(
        identity.identity_key,
        opened.view,
        "intent",
        fields,
        identity.endpoint_id,
        int(time.time()),
    )


def _overlap(cluster: Cluster, room: str, since: dict[str, str]) -> list[Check]:
    """Both link a clone and announce the same path; both hear it once."""
    root = cluster.root / "git"
    root.mkdir(parents=True, exist_ok=True)
    remote = make_remote(root)
    ids = {}
    for name in "ab":
        clone = clone_for(cluster, name, root, remote, f"{name}-clone")
        body = {"room": room, "path": str(clone.path)}
        linked = call(cluster[name], "/code/repos/link", body)
        ids[name] = linked["repo"]["id"] if isinstance(linked, dict) else None
    if not ids["a"] or ids["a"] != ids["b"]:
        return [(False, "A and B link their clones (one repo id)")]
    for name in "ab":
        cluster[name].stop()
        announce(cluster[name], room, ids[name])
    for name in "ab":
        cluster[name].start(cluster.options.relay_only)
    checks: list[Check] = [(True, "A and B link their clones and announce intents")]
    for name, other in (("a", "b"), ("b", "a")):
        found = _exactly(cluster[name], since[name], "overlap")
        named = len(found) == 1 and found[0]["who"] == key_of(cluster[other])
        ok = named and found[0]["data"]["shared"] == [SHARED_PATH]
        checks.append((ok, f"{name} gets one `overlap` naming {other} and {SHARED_PATH}"))
    return checks


def _restart_checks(cluster: Cluster, since: str) -> list[Check]:
    """The same cursor works after a restart and nothing repeats."""
    a = cluster["a"]
    every = ["message", "mention", "join_request", "overlap", "warning", "kick"]
    before = _feed(a, since, every)
    _restart(cluster, a)
    time.sleep(SETTLE_S)
    after = _feed(a, since, every)
    head = _feed(a, before["cursor"], every) if before else None
    return [
        (
            bool(before and after) and after["events"] == before["events"] and not after["reset"],
            "after a restart A's cursor gives the same events, none twice",
        ),
        (bool(head) and head["events"] == [], "and nothing new past the last cursor"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The feed checks, in the order of the scenario description."""
    a, b = cluster["a"], cluster["b"]
    for name in INSTALLS:
        cluster[name].extra_env[BRIEF_LOG_ENV] = str(cluster[name].state_dir / "brief.jsonl")
        _restart(cluster, cluster[name])
    log = _make_room(cluster)
    same = wait_for(lambda: converged([a, b], log), WAIT_S)
    checks: list[Check] = [(same is not None, "A and B converge in a Full trust room")]
    if same is None:
        return checks
    time.sleep(SETTLE_S)  # both take their baseline
    since = {n: _feed(cluster[n], None, ["warning"])["cursor"] for n in "ab"}
    checks += _chat(cluster, log.room, since["a"])
    checks += _join(cluster, log.room, since["a"], a.state_dir / "brief.jsonl")
    checks += _overlap(cluster, log.room, since)
    checks += _restart_checks(cluster, since["a"])
    before_kick = _feed(a, None, ["kick"])["cursor"]
    kicked = call(a, "/admin/kick", {"room": log.room, "member": key_of(b)})
    kicks = _exactly(a, before_kick, "kick")
    checks.append((isinstance(kicked, dict), f"A kicks B ({fingerprint_of(b)})"))
    checks.append((len(kicks) == 1 and kicks[0]["who"] == key_of(b), "A gets one `kick` for B"))
    return checks
