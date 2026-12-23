"""Scenario skills: A imports a skill; B and C each approve it (or not) before it can run.

A owns a full-trust room with B and C. Checks: the import arrives with the reviewed hash and
unapproved everywhere (A included); B reviews, approves and gets the frozen text, kept outside the
room folder; A's later edit is refused until approved; B's auto-approve runs the new version and
turning it off refuses again; C, who never approved, is refused throughout. The dialog is the
console's (U40): the console token stands for Allow here.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, make_room  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import room_folder  # noqa: E402

from signal_rooms.daemon.client import DaemonError  # noqa: E402
from signal_rooms.skills.tree import read_folder  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
SYNC_WAIT_S = 45
NAME = "deploy"
SKILL_TEXT = "---\ndescription: Ship the build\n---\n# Deploy\n"
STEPS_V1, STEPS_V2 = "run the old steps\n", "run the new steps\n"


def _row(install: Install, room: str) -> dict | None:
    """The install's /skills/list row for the skill."""
    reply = call(install, "/skills/list", {"room": room})
    return next((r for r in (reply or {}).get("skills", []) if r["name"] == NAME), None)


def _wait_row(install: Install, room: str, ready) -> dict | None:
    """The row once `ready(row)` holds and it has no problem."""

    def probe() -> dict | None:
        row = _row(install, room)
        return row if row and not row["problem"] and ready(row) else None

    return wait_for(probe, SYNC_WAIT_S)


def _refusal(install: Install, route: str, body: dict) -> str:
    """The words a console call is refused with ("" if it wasn't)."""
    try:
        install.console.call(route, body)
    except DaemonError as error:
        return str(error)
    return ""


def _run(install: Install, room: str) -> dict | None:
    return call(install, "/skills/test/run", {"room": room, "name": NAME}, console=True)


def _import(cluster: Cluster, room: str) -> tuple[str, list[Check]]:
    """A imports a folder from outside the rooms homes; returns the reviewed hash."""
    source = cluster.root / "skill-source"
    (source / "notes").mkdir(parents=True)
    (source / "SKILL.md").write_bytes(SKILL_TEXT.encode())
    (source / "notes" / "steps.md").write_bytes(STEPS_V1.encode())
    digest = read_folder(str(source)).digest
    body = {"room": room, "folder": str(source), "name": NAME, "digest": digest}
    done = call(cluster["a"], "/skills/import", body, console=True)
    checks = [(bool(done) and done["digest"] == digest, "A imports the skill")]
    for name in ("b", "c"):
        row = _wait_row(cluster[name], room, lambda r: r["digest"] == digest)
        ok = bool(row) and row["state"] == "Not approved"
        checks.append((ok, f"{name.upper()} lists it as Not approved with A's hash"))
    for name in ("a", "b"):
        words = _refusal(cluster[name], "/skills/test/run", {"room": room, "name": NAME})
        checks.append(("haven't approved" in words, f"{name.upper()}'s run is refused ({words!r})"))
    return digest, checks


def _approve(cluster: Cluster, room: str, digest: str) -> list[Check]:
    """B reviews and approves; the run gets both files from the frozen copy."""
    b = cluster["b"]
    review = call(b, "/skills/review", {"room": room, "name": NAME})
    texts = {f["path"]: f["text"] for f in (review or {}).get("files", [])}
    body = {"room": room, "name": NAME, "digest": digest}
    approved = call(b, "/skills/approve", body, console=True)
    run = _run(b, room)
    folder = room_folder(b, room)
    copies = list((b.state_dir / "rooms" / room / "skills" / NAME).glob("*.json"))
    return [
        (texts == {"SKILL.md": SKILL_TEXT, "notes/steps.md": STEPS_V1}, "B reviews both files"),
        (approved is not None, "B approves the reviewed hash"),
        (
            bool(run) and run["how"] == "approved" and "run the old steps" in run["block"],
            "B's run is approved and holds the files' text",
        ),
        (
            len(copies) == 1 and not copies[0].is_relative_to(folder),
            "B's frozen copy is under the state folder, not the room folder",
        ),
    ]


def _change(cluster: Cluster, room: str, digest: str) -> list[Check]:
    """A edits a file: B must approve again, or turn auto-approve on."""
    a, b = cluster["a"], cluster["b"]
    steps = room_folder(a, room) / "skills" / NAME / "notes" / "steps.md"
    steps.write_bytes(STEPS_V2.encode())
    row = _wait_row(b, room, lambda r: r["digest"] != digest)
    words = _refusal(b, "/skills/test/run", {"room": room, "name": NAME})
    old = _refusal(b, "/skills/approve", {"room": room, "name": NAME, "digest": digest})
    checks = [
        (bool(row) and row["state"] == "Changed since you approved", "B lists it as changed"),
        ("changed" in words, f"B's run is refused ({words!r})"),
        ("changed" in old, f"approving the old hash is refused ({old!r})"),
    ]
    call(b, "/skills/auto-approve", {"room": room, "on": True}, console=True)
    run = _run(b, room)
    ok = bool(run) and run["how"] == "auto" and "run the new steps" in run["block"]
    checks.append((ok, "with auto-approve on, B's run gets A's new text"))
    call(b, "/skills/auto-approve", {"room": room, "on": False}, console=True)
    words = _refusal(b, "/skills/test/run", {"room": room, "name": NAME})
    checks.append(("changed" in words, "turned off, B's run is refused again"))
    words = _refusal(cluster["c"], "/skills/test/run", {"room": room, "name": NAME})
    checks.append(("haven't approved" in words, "C, who never approved, is still refused"))
    return checks


def run(cluster: Cluster) -> list[Check]:
    """The skill checks, in the order of the scenario description."""
    log = make_room(cluster)
    members = [cluster[n] for n in "abc"]
    same = wait_for(lambda: converged(members, log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C show one log head and hello closed")]
    if same is None:
        return checks
    digest, imported = _import(cluster, log.room)
    checks += imported
    checks += _approve(cluster, log.room, digest)
    checks += _change(cluster, log.room, digest)
    return checks
