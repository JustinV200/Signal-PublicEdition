"""The JSON the skill routes answer with: list rows, the review and the dialog's words.

Part of skills/. Everything here but the fixed wording is member text; the CLI frames it.
"""

from pathlib import Path
from typing import Any

from signal_rooms.skills.catalog import RoomSkill
from signal_rooms.skills.describe import description_of
from signal_rooms.skills.model import SKILL_FILE, SkillRefused, SkillSnapshot
from signal_rooms.skills.reading import read_snapshot
from signal_rooms.store import RoomSettings

APPROVE, AUTO_APPROVE_ON = "approve", "auto_approve_on"
PREVIEW_OPS = (APPROVE, AUTO_APPROVE_ON)
# A bigger SKILL.md gets no description, so listing stays cheap under the room's sync lock.
MAX_DESCRIPTION_SOURCE_BYTES = 256 << 10
_TITLES = {
    APPROVE: "Approve this room skill?",
    AUTO_APPROVE_ON: "Auto-approve this room's skills?",
}
RUNS_LINE = "Its instructions will run on this PC with the tools you allowed in this room."
AUTO_LINE = (
    "Any member can add or change a skill here, and it will run on this PC without asking you."
)


def _description(folder: Path | None, skill: RoomSkill) -> str:
    """The description from SKILL.md's verified bytes, "" while it can't be read."""
    entry = next((e for e in skill.files if e.path == SKILL_FILE), None)
    if folder is None or entry is None or entry.version.size > MAX_DESCRIPTION_SOURCE_BYTES:
        return ""
    try:
        only = RoomSkill(skill.name, skill.digest, (entry,), None)
        text = read_snapshot(folder, only).files[0].text
    except SkillRefused:
        return ""
    return description_of(text or "")


def _state(skill: RoomSkill, settings: RoomSettings) -> str:
    """The approval state in words."""
    pinned = settings.approved_skills.get(skill.name)
    if pinned == skill.digest:
        return "approved"
    if settings.skill_auto_approve:
        return "auto-approved"
    return "Changed since you approved" if pinned else "Not approved"


def row(folder: Path | None, skill: RoomSkill, settings: RoomSettings) -> dict[str, Any]:
    """One skill in the list. Pass `folder` only while holding the room's sync lock; without it
    the description is "" (it "can't be read right now")."""
    return {
        "name": skill.name,
        "digest": skill.digest,
        "file_count": len(skill.files),
        "total_bytes": skill.total_bytes,
        "state": _state(skill, settings),
        "description": _description(folder, skill),
        "problem": skill.problem[1] if skill.problem else None,
    }


def review(skill: RoomSkill, snapshot: SkillSnapshot, authors: list[str]) -> dict[str, Any]:
    """The review: every file with its author and text. `authors` follows the files' order."""
    files = []
    for file, author in zip(snapshot.files, authors, strict=True):
        item = {
            "path": file.path,
            "size": len(file.data),
            "sha256": file.sha256,
            "author": author,
            "binary": file.text is None,
            "text": file.text,
        }
        if file.text is None:
            item["note"] = "binary, not shown"
        files.append(item)
    return {
        "name": skill.name,
        "digest": snapshot.digest,
        "file_count": len(files),
        "total_bytes": skill.total_bytes,
        "files": files,
    }


def _preview(op: str, reason: str | None, lines: list[str]) -> dict[str, Any]:
    return {
        "op": op,
        "allowed": reason is None,
        "reason": reason,
        "needs_dialog": True,
        "title": _TITLES[op],
        "lines": lines,
    }


def refused_preview(op: str, reason: str) -> dict[str, Any]:
    """The preview of something that isn't allowed."""
    return _preview(op, reason, [])


def approve_preview(skill: RoomSkill, authors: list[str]) -> dict[str, Any]:
    """The words for approving `skill` (already checked, so its name is plain)."""
    lines = [
        f"Skill: {skill.name}",
        f"Files: {len(skill.files)}",
        f"Added or changed by: {', '.join(authors)}",
        f"Hash: {skill.digest}",
        RUNS_LINE,
    ]
    return _preview(APPROVE, None, lines)


def auto_preview() -> dict[str, Any]:
    """The words for turning auto-approve on."""
    return _preview(AUTO_APPROVE_ON, None, [AUTO_LINE])
