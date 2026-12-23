"""Scenario wip: WIP reaches the other member as a git ref, clashes warn, forged offers do nothing.

A and B are full-trust members of one room; each links its own clone of one bare remote. A edits a
tracked file, adds an untracked one and commits `.env` locally. Within the 3 minute snapshot cycle
B must hold A's snapshot at refs/signal/peers/<A fp>/wip: the edit and the new file present, `.env`
at its base value, one commit whose only parent is the merge-base, and B's index, HEAD, own refs
and worktree unchanged (spec 7.9a rows 1, 2, 4). B has meanwhile changed the same line of the same
file, uncommitted, so A and B must each get a `conflict` event naming the other and app.py, with
both clones unchanged (row 3). Then A sends B a forged offer (an extra `ref`
field), which B refuses, and a well-formed offer for a bundle planted in A's wip_out. A serves only
bundles it made itself, so B gets nothing from it and its refs stay as they were.
"""

import hashlib
import subprocess
import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.sync_room import RoomLog, signer_of  # noqa: E402
from fakes.wip_repos import Clone, make_remote  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged  # noqa: E402
from msg_echo import link_of  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import clone_for, load_identity, register  # noqa: E402

from signal_rooms.code.bundle import Offer  # noqa: E402
from signal_rooms.code.bundle.repo import bundle_name  # noqa: E402
from signal_rooms.identity import fingerprint  # noqa: E402
from signal_rooms.paths import room_state_dir  # noqa: E402
from signal_rooms.sidecar import SidecarError  # noqa: E402
from signal_rooms.wire import FrameError, encode_request, parse_reply  # noqa: E402

INSTALLS = ("a", "b")
CONVERGE_WAIT_S = 90
FIRST_ATTEMPT_S = 10  # A's first snapshot attempt runs with nothing to share
CYCLE_S = 180
ARRIVE_WAIT_S = CYCLE_S + 30
ARRIVE_LIMIT_S = CYCLE_S + 20
FORGED_WAIT_S = 20
REFUSAL_TEXT = "no such bundle"  # A's answer to a chunk of a bundle it didn't make
STORE_GAP_S = 65  # B stores at most one bundle a minute from one member
SEND_TIMEOUT_MS = 20_000
CLASH_FILE = "app.py"  # A and B change its second line differently
A_TEXT, B_TEXT = "line1\nA-EDIT\nline3\n", "line1\nB-EDIT\nline3\n"
SIGNAL_REFS = "refs/signal/"  # the daemons' own refs; everything else is the member's


def _make_room(cluster: Cluster) -> RoomLog:
    """A full-trust room owned by A with B as a member: all of it on A, the create entry on B."""
    people = {
        n: signer_of(SimpleNamespace(identity=load_identity(cluster[n].state_dir))) for n in "ab"
    }
    log = RoomLog(people["a"], "full_trust")
    log.join(people["b"], [people["a"]])
    for name in "ab":
        install = cluster[name]
        records = log.records() if name == "a" else log.records(1)
        register(install.state_dir, install.rooms_home, log, records)
    return log


def _link_clones(cluster: Cluster, room: str) -> tuple[dict[str, Clone], str] | None:
    """A bare remote, a clone per member linked through the console; (clones, repo id) or None."""
    root = cluster.root / "git"
    root.mkdir(parents=True, exist_ok=True)
    remote = make_remote(root)
    clones = {n: clone_for(cluster, n, root, remote, f"{n}-clone") for n in "ab"}
    ids = []
    for name, clone in clones.items():
        linked = call(
            cluster[name], "/code/repos/link", {"room": room, "path": str(clone.path)}, True
        )
        ids.append(linked["repo"]["id"] if linked and "repo" in linked else None)
    return (clones, ids[0]) if ids[0] and ids[0] == ids[1] else None


def _resolve(clone: Clone, ref: str) -> str | None:
    """The commit `ref` points at in the clone, or None."""
    try:
        return clone.git("rev-parse", "-q", "--verify", f"{ref}^{{commit}}")
    except subprocess.CalledProcessError:
        return None


def _refused(sender: Install, target: Install, room: str, args: dict) -> bool | None:
    """Send A's `wip_offer` rpc to B from A's sidecar: True if refused, False if queued."""
    frame = encode_request("rpc", room, {"method": "wip_offer", "args": args})
    relay = target.status()["sidecar"]["home_relay"]
    try:
        raw = link_of(sender).send(
            target.node_id, frame, relay_url=relay, timeout_ms=SEND_TIMEOUT_MS
        )
        reply = parse_reply(raw["frame"], "rpc")
    except (SidecarError, FrameError) as error:
        print(f"the offer was refused outright: {error}")
        return True
    print(f"B answered: ok={reply.ok} {reply.error or reply.body}")
    return not reply.ok


def _logged(path: Path, text: str, repo_id: str) -> bool | None:
    """True once a line of the daemon log has `text` and the repo id (None until then)."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return True if any(text in line and repo_id in line for line in lines) else None


def _plant_forged_bundle(a: Clone, repo_id: str, out: Path) -> Offer:
    """A bundle A's daemon didn't make, in A's wip_out, and a clean offer for it."""
    base = a.git("merge-base", "HEAD", "origin/main")
    forged = a.git("commit-tree", f"{base}^{{tree}}", "-p", base, "-m", "forged")
    a.git("update-ref", "refs/heads/forge", forged)
    out.mkdir(parents=True, exist_ok=True)
    path = out / bundle_name(repo_id, forged)
    a.git("bundle", "create", "-q", str(path), "refs/heads/forge", "refs/heads/main", f"^{base}")
    a.git("update-ref", "-d", "refs/heads/forge")
    data = path.read_bytes()
    return Offer(repo_id, forged, base, len(data), hashlib.sha256(data).hexdigest())


def _forged_checks(
    cluster: Cluster, room: str, a: Clone, b: Clone, ctx: SimpleNamespace
) -> list[Check]:
    """Row 4: a forged offer and a planted bundle change nothing on B."""
    real = ctx.commit
    time.sleep(STORE_GAP_S)  # else B drops the offer for the rate limit, not for being forged
    extra = {**ctx.offer.to_args(), "ref": "refs/heads/main"}
    extra_refused = _refused(cluster["a"], cluster["b"], room, extra)
    out = room_state_dir(cluster["a"].state_dir, room) / "wip_out"
    log_path = cluster["b"].state_dir / "run.log"
    forged = _plant_forged_bundle(a, ctx.offer.repo, out)
    queued = _refused(cluster["a"], cluster["b"], room, forged.to_args())
    refusal = wait_for(lambda: _logged(log_path, REFUSAL_TEXT, ctx.offer.repo), FORGED_WAIT_S)
    peers = b.git("for-each-ref", "--format=%(refname)", "refs/signal/peers/").splitlines()
    return [
        (extra_refused is True, "an offer with an extra `ref` field is refused"),
        (queued is False, "a well-formed offer for the planted bundle reaches B's queue"),
        (refusal is not None, "B asks for it and A answers that there is no such bundle"),
        (_resolve(b, forged.commit) is None, "B got nothing from the planted file"),
        (_resolve(b, ctx.ref) == real, "B's peer ref is still A's real snapshot"),
        (peers == [ctx.ref], "B holds no other ref under refs/signal/peers/"),
        (
            b.state(SIGNAL_REFS) == ctx.before,
            "B's index, HEAD, own refs and worktree are unchanged",
        ),
    ]


def _key(install: Install) -> str:
    return load_identity(install.state_dir).identity_public_key


def _cursor(install: Install) -> str:
    """Where the install's event feed stands now."""
    return call(install, "/events/list", {"kinds": ["conflict"]})["cursor"]


def _conflict_event(install: Install, since: str, other: Install) -> dict | None:
    """The install's `conflict` event with `other` over the clashing file, or None."""
    reply = call(install, "/events/list", {"kinds": ["conflict"], "since": since})
    for event in (reply or {}).get("events", []):
        data = event["data"]
        if (event["who"], data["shared"], data["with_main"]) == (_key(other), [CLASH_FILE], False):
            return event
    return None


def _conflict_checks(
    cluster: Cluster, clones: dict[str, Clone], ctx: SimpleNamespace
) -> list[Check]:
    """Row 3: each side is warned about the other, and neither clone is touched."""
    checks: list[Check] = []
    for name, other in (("a", "b"), ("b", "a")):
        found = wait_for(
            partial(_conflict_event, cluster[name], ctx.since[name], cluster[other]), ARRIVE_WAIT_S
        )
        if found:
            print(f"{name}'s warning: {found['data']['text']}")
        checks.append((found is not None, f"{name} gets a `conflict` with {other} on {CLASH_FILE}"))
    same_a = clones["a"].state(SIGNAL_REFS) == ctx.before_a
    same_b = clones["b"].state(SIGNAL_REFS) == ctx.before
    return checks + [(same_a and same_b, "both clones are unchanged after the warnings")]


def _arrival_checks(a: Clone, b: Clone, ctx: SimpleNamespace) -> list[Check]:
    """Rows 1 and 2: the snapshot's content, its single parent and B's untouched clone."""
    commit = ctx.commit
    parents = b.git("rev-list", "--parents", "-n1", commit).split()[1:] if commit else []
    show = lambda path: b.git("show", f"{commit}:{path}") if commit else None  # noqa: E731
    return [
        (
            commit is not None,
            f"A's snapshot reaches B within {ARRIVE_LIMIT_S} s ({ctx.seconds:.0f} s)",
        ),
        (bool(commit) and show(CLASH_FILE) == A_TEXT.strip(), "B's copy has A's uncommitted edit"),
        (bool(commit) and show("new.py") == "print('new')", "B's copy has A's untracked file"),
        (bool(commit) and show(".env") == "OLD=1", ".env is at its base value (OLD=2 stays on A)"),
        (
            parents == [a.git("merge-base", "HEAD", "origin/main")],
            "one commit whose parent is the merge-base",
        ),
        (
            b.state(SIGNAL_REFS) == ctx.before,
            "B's index, HEAD, own refs and worktree are unchanged",
        ),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The WIP checks, in the order of the scenario description."""
    a_install, b_install = cluster["a"], cluster["b"]
    log = _make_room(cluster)
    same = wait_for(lambda: converged([a_install, b_install], log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A and B show one log head and hello closed")]
    linked = _link_clones(cluster, log.room) if same is not None else None
    checks.append((linked is not None, "A and B link their clones (one repo id)"))
    if linked is None:
        return checks
    clones, repo_id = linked
    a, b = clones["a"], clones["b"]
    time.sleep(FIRST_ATTEMPT_S)
    b.write(CLASH_FILE, B_TEXT)
    ctx = SimpleNamespace(before=b.state(SIGNAL_REFS))
    ctx.since = {name: _cursor(cluster[name]) for name in "ab"}
    ctx.ref = (
        "refs/signal/peers/"
        + fingerprint(bytes.fromhex(load_identity(a_install.state_dir).identity_public_key))
        + "/wip"
    )
    a.write(CLASH_FILE, A_TEXT)
    a.write("new.py", "print('new')")
    a.write(".env", "OLD=2\n")
    a.git("add", ".env")
    a.git("commit", "-qm", "local env")
    ctx.before_a = a.state(SIGNAL_REFS)
    started = time.monotonic()
    ctx.commit = wait_for(lambda: _resolve(b, ctx.ref), ARRIVE_WAIT_S)
    ctx.seconds = time.monotonic() - started
    checks += _arrival_checks(a, b, ctx)
    if ctx.commit is None:
        return checks
    checks += _conflict_checks(cluster, clones, ctx)
    parent = b.git("rev-list", "--parents", "-n1", ctx.commit).split()[1]
    ctx.offer = Offer(repo_id, ctx.commit, parent, 1, "0" * 64)
    return checks + _forged_checks(cluster, log.room, a, b, ctx)
