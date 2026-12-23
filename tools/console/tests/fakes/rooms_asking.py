"""One row per dialog: the request, the daemon's state, what is shown and what is sent."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fakes.rooms_replies import SUMMARY
from fakes.rooms_room import (
    DIGEST,
    FINGERPRINTS,
    JO_KEY,
    OWN_KEY,
    PRIYA_KEY,
    ROOM,
    SAM_KEY,
    admin_view,
    person_of,
)

HERE = f"/api/rooms/{ROOM}"
HELD_DIGEST = "ee" * 32
SKILL = "notes"
REV = 912_345
OWN_LINE = "Daemon words about the action."


def preview(*lines: str, needs_dialog: bool = True) -> dict[str, Any]:
    return {
        "op": "x",
        "allowed": True,
        "reason": None,
        "needs_dialog": needs_dialog,
        "title": "Daemon title?",
        "fingerprint": None,
        "lines": list(lines),
        "voids": [],
    }


def access(**changes: Any) -> dict[str, Any]:
    reply = {"tool_picks": ["Read"], "room_full_auto": False, "contribute": False}
    return {**reply, "contributing": False, "rev": REV, **changes}


def file_row(path: str, text: str | None, author: str = "Sam") -> dict[str, Any]:
    row = {"path": path, "size": 3, "sha256": "ab" * 32, "author": author}
    row |= {"binary": text is None, "text": text}
    return row if text is not None else {**row, "note": "binary, not shown"}


def review(*files: dict[str, Any], name: str = SKILL) -> dict[str, Any]:
    rows = list(files) or [file_row("SKILL.md", "hi")]
    return {
        "name": name,
        "digest": DIGEST,
        "file_count": len(rows),
        "total_bytes": 3 * len(rows),
        "files": rows,
    }


def skills(state: str = "Changed since you approved", name: str = SKILL) -> dict[str, Any]:
    row = {"name": name, "digest": DIGEST, "file_count": 1, "total_bytes": 3}
    row |= {"state": state, "description": "", "problem": None}
    return {"available": True, "reason": None, "auto_approve": False, "skills": [row]}


def view(**changes: Any) -> dict[str, Any]:
    return admin_view(kicked=[person_of(PRIYA_KEY)], **changes)


def state() -> dict[str, Any]:
    """Every read the dialogs make, by daemon path."""
    return {
        "/admin/view": view(),
        "/admin/preview": preview(OWN_LINE),
        "/agent/access": access(),
        "/skills/review": review(),
        "/skills/preview": preview("Any member can add or change a skill here."),
        "/skills/list": skills(),
        "/files/deletes": {"held": 30, "digest": HELD_DIGEST, "sample": ["a.txt", "b.txt"]},
        "/admin/opt_in/summary": SUMMARY,
        "/code/share/setting": {"file_sharing": "ask"},
    }


@dataclass(frozen=True)
class Row:
    """One dialog.

    Attributes:
        shows: Text the message must hold: one for every field of the write.
        change: (daemon path, its new reply) while the dialog is up.
    """

    name: str
    route: str
    body: dict[str, Any]
    path: str
    sent: dict[str, Any]
    title: str
    shows: tuple[str, ...]
    change: tuple[str, Any]
    reply: Any = field(default_factory=lambda: {"also": []})


def _key(key: str) -> str:
    return f"Key: {FINGERPRINTS[key]}\n"


def _member(name: str, key: str, title: str, path: str, **extra: Any) -> Row:
    return Row(
        name,
        name,
        {"member": key},
        path,
        {"room": ROOM, "member": key, **extra},
        title,
        (_key(key), "Member: "),
        ("/admin/preview", preview(OWN_LINE, "This also changes: one more thing.")),
    )


def _about_room(name: str, body: dict, path: str, sent: dict, title: str, *shows: str) -> Row:
    change = ("/admin/preview", preview("Other words now."))
    return Row(name, name, body, path, {"room": ROOM, **sent}, title, shows, change)


def _tools(name: str, body: dict, sent: dict, title: str, *shows: str) -> Row:
    change = ("/agent/access", access(rev=REV + 7))
    sent = {"room": ROOM, **sent, "was": REV}
    reply: Callable = access
    return Row(name, "access", body, "/agent/access/set", sent, title, shows, change, reply())


ROWS = [
    _member("kick", JO_KEY, "Kick this member?", "/admin/kick"),
    _member("promote", JO_KEY, "Make this member a manager?", "/admin/promote"),
    _member("demote", OWN_KEY, "Make this manager a plain member?", "/admin/demote"),
    _member("reinstate", PRIYA_KEY, "Let this member back into the room?", "/admin/reinstate"),
    Row(
        "powers",
        "powers",
        {"member": OWN_KEY, "powers": ["clear"]},
        "/admin/powers",
        {"room": ROOM, "member": OWN_KEY, "powers": ["clear"]},
        "Change what this manager can do?",
        (_key(OWN_KEY), "They may then: clear the room's agent thread."),
        ("/admin/view", view(members=[*view()["members"][:1], *view()["members"][2:]])),
    ),
    Row(
        "grants",
        "grants",
        {"member": JO_KEY, "grants": ["settings"]},
        "/admin/grant",
        {"room": ROOM, "member": JO_KEY, "grant": "settings", "on": True},
        "Give this member a permission?",
        (_key(JO_KEY), "They get this permission: change room settings."),
        ("/admin/preview", preview("This also changes: something.")),
    ),
    _about_room("end", {}, "/admin/end", {}, "End the room?", OWN_LINE),
    _about_room(
        "mode",
        {"mode": "secure"},
        "/admin/mode",
        {"mode": "secure"},
        "Change the room's mode?",
        "From Full trust to Secure.",
    ),
    _about_room(
        "setting",
        {"key": "name", "value": "Ops two"},
        "/admin/setting",
        {"key": "name", "value": "Ops two"},
        "Rename this room?",
        'New name: "Ops two"',
    ),
    _about_room(
        "setting",
        {
            "key": "payer",
            "value": {"runsOn": "member", "member": SAM_KEY, "include": [JO_KEY], "exclude": []},
            "was": {"runsOn": "asker", "member": None, "include": [], "exclude": []},
        },
        "/admin/setting",
        {
            "key": "payer",
            "value": {"runs_on": "member", "member": SAM_KEY, "include": [JO_KEY], "exclude": []},
        },
        "Change who pays for asks here?",
        "Asks will run on one member's PC.",
        _key(SAM_KEY),
        'Include C0C0 7A2B: "Jo Park"',
    ),
    _about_room(
        "leave",
        {"deleteCopy": True},
        "/admin/leave",
        {"delete_copy": True},
        "Leave this room and delete your copy?",
        "Your copy of the files is deleted",
    ),
    _tools(
        "full-auto",
        {"fullAuto": True},
        {"room_full_auto": True},
        "Turn on room full auto?",
        "every tool on this PC without asking",
    ),
    _tools(
        "contribute",
        {"contribute": True},
        {"contribute": True},
        "Run other members' asks on this PC?",
        "use your Claude plan",
    ),
    _tools(
        "add-picks",
        {"addPicks": ["Shell"]},
        {"tool_picks": ["Read", "Shell"]},
        "Let this room use these tools on this PC?",
        "Shell can do anything you can do on this PC.\nTools: Shell, Read\n",
    ),
    Row(
        "skill-approve",
        "skill-approve",
        {"name": SKILL, "digest": DIGEST},
        "/skills/approve",
        {"room": ROOM, "name": SKILL, "digest": DIGEST},
        "Approve this room skill?",
        (f"Hash: {DIGEST}\n", 'Skill: "notes"', "It runs with the tools you allowed"),
        ("/skills/list", skills("Not approved")),
        {"name": SKILL},
    ),
    Row(
        "skill-auto",
        "skill-auto",
        {"on": True},
        "/skills/auto-approve",
        {"room": ROOM, "on": True},
        "Auto-approve this room's skills?",
        ("Any member can add or change a skill here.",),
        ("/agent/access", access(room_full_auto=True)),
        {"auto_approve": True},
    ),
    Row(
        "deletes-send",
        "deletes-send",
        {"count": 30},
        "/files/deletes/send",
        {"room": ROOM, "count": 30, "digest": HELD_DIGEST},
        "Delete these files for everyone?",
        ("30 files will be deleted", 'File: "a.txt"', "and 28 more"),
        ("/files/deletes", {"held": 30, "digest": "dd" * 32, "sample": ["a.txt", "b.txt"]}),
        {"sent": 30},
    ),
    Row(
        "opt-in",
        "opt-in",
        {"summary": SUMMARY["hash"], "trustConfirm": True},
        "/admin/opt_in",
        {"room": ROOM, "summary": SUMMARY["hash"], "trust_confirm": True},
        "Opt in to Full trust in this room?",
        ("Files in the room folder sync", "can ask you to put files in this room."),
        ("/admin/opt_in/summary", {**SUMMARY, "hash": "99" * 32}),
        {"entry": "11" * 32},
    ),
    Row(
        "share-setting",
        "share-setting",
        {"sharing": "on"},
        "/code/share/setting",
        {"room": ROOM, "file_sharing": "on"},
        "Let agents share files without asking?",
        ("without asking you", "Every member gets them."),
        ("/code/share/setting", {"file_sharing": "off"}),
        {"file_sharing": "on"},
    ),
]
