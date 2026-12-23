"""Room files and room skills, including the review of one skill.

Part of rooms/shapes.
"""

from typing import Any

from signal_console.rooms.shapes.fields import (
    NAME_CHARS,
    PATH_CHARS,
    count,
    exact,
    hex_or_none,
    is_on,
    is_shown,
    iso_or_none,
    kept,
    line,
    number,
    obj,
    one_of,
    page_words,
    strings,
    text_or_none,
)
from signal_console.rooms.shapes.people import Named, named
from signal_console.rooms.shapes.told import NOT_SHOWN, MayBeEmpty, is_told

# The daemon's words for a state -> ours.
FILE_STATES = {"synced": "synced", "syncing": "syncing", "waiting for sync": "waiting"}
SKILL_STATES = {
    "approved": "approved",
    "auto-approved": "auto_approved",
    "Changed since you approved": "changed",
    "Not approved": "not_approved",
}
# The same note the import review shows (skills/imports).
BINARY_NOTE = "binary, not shown"
UNSHOWABLE_NOTE = "this file can't be shown, so the skill can't be approved"
AGENT_CHARS = 80  # an agent's label, as long as the daemon takes one
# The daemon lists a folder's casefolded name, up to 3 times as long as the 255 it takes. It
# won't run one that long, and says why.
SKILL_NAME_CHARS = 765


def room_file(raw: object, names: dict[str, Named]) -> dict[str, Any] | None:
    """RoomFile from a /files/list row, or None without a usable path.

    `agent` None says only that no agent shared it through Signal, not that a person added it.
    """
    source = obj(raw)
    path = exact(source.get("path"), PATH_CHARS)  # sent back to open it, so never cleaned
    if path is None:
        return None
    version = source.get("version")
    version = version if isinstance(version, str) else ""
    state = FILE_STATES[one_of(source.get("state"), FILE_STATES, "waiting for sync")]
    return {
        "path": path,
        "size": count(source.get("size")),
        "author": named(source.get("author"), names),
        "agent": text_or_none(source.get("agent"), AGENT_CHARS),
        "version": version,
        "state": state,
        "done": number(source.get("done")) if state == "syncing" else None,
        "syncedAt": iso_or_none(source.get("synced_at")),
        # Only a real `false` allows Open, as the page's parser reads it too.
        "executable": source.get("executable") is not False,
        "conflict": is_on(source.get("conflict")),
        "note": page_words(source.get("note"), "couldn't read or write this file on this PC"),
    }


def room_skill(raw: object) -> dict[str, Any] | None:
    """RoomSkill from a /skills/list row, or None without its name or digest.

    One with a `problem` was refused, so it's never shown as approved, whatever its state says.
    """
    source = obj(raw)
    name, digest = exact(source.get("name"), SKILL_NAME_CHARS), hex_or_none(source.get("digest"))
    if name is None or digest is None:
        return None
    is_refused = source.get("problem") is not None
    said = "Not approved" if is_refused else source.get("state")
    return {
        "name": name,
        "digest": digest,
        "description": line(source.get("description")),
        "fileCount": count(source.get("file_count")),
        "totalBytes": count(source.get("total_bytes")),
        "state": SKILL_STATES[one_of(said, SKILL_STATES, "Not approved")],
        "problem": text_or_none(source.get("problem")),
    }


def skills_part(raw: object) -> dict[str, Any]:
    """RoomSkillsPart from a /skills/list reply."""
    source = obj(raw)
    return {
        "available": is_on(source.get("available")),
        "reason": text_or_none(source.get("reason")),
        "autoApprove": is_on(source.get("auto_approve")),
        "skills": kept(source.get("skills"), room_skill),
    }


def _file_told(shown: dict[str, Any]) -> dict[str, Any]:
    """What one file of a review tells, in the daemon's fields; its text may be blank."""
    fields = ("path", "size", "sha256", "binary")
    return {
        **{field: shown[field] for field in fields},
        "text": MayBeEmpty(shown["text"]),
        "author": NOT_SHOWN,  # U40c's dialog names the authors
        # On a binary file we have our own; a text file's note would be lost, so it blocks.
        **({"note": NOT_SHOWN} if shown["binary"] else {}),
    }


def _review_file(raw: object) -> dict[str, Any]:
    """One file of a review; one that can't be shown whole is kept, with a note saying so."""
    source = obj(raw)
    path, text = exact(source.get("path"), PATH_CHARS), source.get("text")
    readable = source.get("binary") is False and isinstance(text, str)
    shown = {
        "path": path if is_shown(path) else "",
        "size": count(source.get("size")),
        "sha256": hex_or_none(source.get("sha256")) or "",
        "binary": not readable,
        "text": text if readable else None,
    }
    if not is_told(source, _file_told(shown)):
        return {**shown, "note": UNSHOWABLE_NOTE}
    return shown if readable else {**shown, "note": BINARY_NOTE}


def skill_review(raw: object, room_name: object) -> dict[str, Any]:
    """The import review's shape for a /skills/review reply; each file's `author` is dropped.

    Every file row is kept and `fileCount` is the daemon's. `digest` is "" unless the page tells
    the whole review: the page's parser and the approve route refuse such a review.
    """
    source, room = obj(raw), line(room_name, NAME_CHARS)
    found = source.get("files")
    shown = {
        "name": exact(source.get("name"), SKILL_NAME_CHARS) or "",
        "source": f"room {room}" if is_shown(room) else "a room whose name couldn't be read",
        "digest": hex_or_none(source.get("digest")) or "",
        "fileCount": count(source.get("file_count")),
        "totalBytes": count(source.get("total_bytes")),
        "files": [_review_file(item) for item in found] if isinstance(found, list) else [],
        "diff": None,
    }
    told = {
        "name": shown["name"],
        "digest": shown["digest"],
        "file_count": len(shown["files"]),  # not `fileCount`: every file must be here
        "total_bytes": shown["totalBytes"],
        "files": [_file_told(file) for file in shown["files"]],
    }
    return shown if is_told(source, told) else {**shown, "digest": ""}


def held_deletes(raw: object) -> dict[str, Any] | None:
    """`heldDeletes` from a /files/deletes reply, or None when nothing is held.

    `count` is sent back to confirm them, so only a real number counts.
    """
    source = obj(raw)
    held = number(source.get("held"))
    return {"count": held, "sample": strings(source.get("sample"))} if held else None
