"""`skill-approve` and `skill-auto`: letting a room's skills run on this PC.

Part of rooms/actions/asking. Only the digest whose complete review this server handed to a
page can be approved. `skill-unapprove` shares no lock with these, so the second look reads
the skill's state again.
"""

import contextlib
from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError, text_field
from signal_console.rooms.actions.asking.now import RoomNow, Tools
from signal_console.rooms.actions.asking.preview import allowed_preview
from signal_console.rooms.actions.asking.run import ask
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.actions.takes import id_value
from signal_console.rooms.checks import flag_field
from signal_console.rooms.power import AUTHOR_CUT, is_plain, said
from signal_console.rooms.reads import RoomReads
from signal_console.rooms.shapes import SKILL_NAME_CHARS, skill_review

APPROVE, AUTO = "/skills/approve", "/skills/auto-approve"
SHOWN_AUTHORS = 2
NOT_SHOWN_WORDS = "Open this skill's review first."
INCOMPLETE_WORDS = "This review isn't complete, so it can't be approved."
CHANGED_WORDS = "The skill changed since you reviewed it. Review it again."
NOT_LISTED_WORDS = "Couldn't find that skill in the room's list, so it can't be approved."


def _changed() -> RoomsError:
    return RoomsError(409, "skill_changed", CHANGED_WORDS)


async def _review(reads: RoomReads, name: str) -> tuple[dict[str, Any], list[Any]]:
    """The review as a page gets it, and the daemon's raw file rows."""
    raw = await reads.get("/skills/review", name=name)
    view = await reads.maybe("/admin/view")
    return skill_review(raw, (view.value or {}).get("name")), raw.get("files") or []


async def _listed_state(reads: RoomReads, name: str, digest: str) -> Any:
    """The skill's state in the room's list right now, so an unapprove is noticed."""
    rows = (await reads.get_list("/skills/list")).value["skills"]
    row = next((row for row in rows if row.get("name") == name), None)
    if row is None:
        raise RoomsError(409, "refused", NOT_LISTED_WORDS)
    if row.get("digest") != digest:
        raise _changed()
    return row.get("state")


async def _preview(call: Call, op: str, **fields: str) -> tuple[str, tuple[str, ...]]:
    """`/skills/preview`, read afresh; `allowed_preview` is the whole check of its reply."""
    body = {"room": call.room, "op": op, **fields}
    reply = await call.service.client.read("/skills/preview", body)
    return allowed_preview("/skills/preview", reply)


def _authors_line(rows: list[Any]) -> str:
    """Up to two authors, each in their own quotes, and how many more."""
    authors = sorted({str(row.get("author") or "") for row in rows})
    first, *rest = authors or [""]
    line = said("Added or changed by", first, AUTHOR_CUT)
    for author in rest[: SHOWN_AUTHORS - 1]:
        line += ", " + said("and", author, AUTHOR_CUT).removeprefix("and: ")
    more = len(authors) - SHOWN_AUTHORS
    return f"{line} and {more} more" if more > 0 else line


def _file_lines(digest: str, files: list[Mapping[str, Any]]) -> list[str]:
    """What we know about the bytes: the hash, how many files, and what can't be read."""
    lines = [f"Hash: {digest}", f"Files: {len(files)}"]
    hidden = sum(not file["binary"] and not is_plain(file["text"]) for file in files)
    if hidden:
        lines.append(f"Careful: {hidden} of its files hold characters you can't see.")
    if binaries := sum(file["binary"] for file in files):
        lines.append(
            f"{binaries} of its files aren't text. They aren't handed to the agent with this "
            "skill, but they are in the room's folder."
        )
    return lines


async def _approve(call: Call) -> dict[str, Any]:
    name = text_field(call.body, "name", SKILL_NAME_CHARS)
    digest = id_value(call.body, "digest")
    if not call.service.shown_skills.is_shown(call.room or "", name, digest):
        raise RoomsError(409, "not_shown", NOT_SHOWN_WORDS)

    async def question() -> Any:
        reads = call.reads()
        shaped, rows = await _review(reads, name)
        if not shaped["digest"]:
            raise RoomsError(409, "refused", INCOMPLETE_WORDS)
        if shaped["digest"] != digest or shaped["name"] != name:
            raise _changed()
        compared = await _preview(call, "approve", name=name, digest=digest)
        state = await _listed_state(reads, name, digest)
        tools = await Tools.read(reads)
        now = await RoomNow.read(reads)
        fixed = (
            *_file_lines(digest, shaped["files"]),
            "Its instructions will run on this PC.",
            tools.line(),
        )
        shown = now.question(
            "Approve this room skill?",
            fixed,
            (said("Skill", name), _authors_line(rows)),
            (state, tools, *compared),
        )
        return {"room": call.room, "name": name, "digest": digest}, shown

    try:
        await ask(call, APPROVE, question)
    except RoomsError as error:
        if error.code == "skill_changed":
            await _attach_review(call, name, error)
        raise
    return {}


async def _attach_review(call: Call, name: str, error: RoomsError) -> None:
    """Put the skill as it is now on the refusal, and note it as handed over."""
    # A failed read leaves the first refusal as it was, which is the one to tell.
    with contextlib.suppress(RoomsError):
        shaped, _ = await _review(call.reads(), name)
        error.extra["review"] = shaped
        if shaped["digest"]:
            call.service.shown_skills.opened(call.room or "", name, shaped["digest"])


async def _auto(call: Call) -> dict[str, Any]:
    if not flag_field(call.body, "on"):
        await take_back(call, AUTO, {"room": call.room, "on": False})
        return {"autoApprove": False}

    async def question() -> Any:
        reads = call.reads()
        title, lines = await _preview(call, "auto_approve_on")
        listed = (await reads.get_list("/skills/list")).value
        tools = await Tools.read(reads)
        now = await RoomNow.read(reads)
        shown = now.question(
            "Auto-approve this room's skills?",
            (*lines, tools.line()),
            compared=(title, listed["auto_approve"], tools),
        )
        return {"room": call.room, "on": True}, shown

    reply = await ask(call, AUTO, question)
    if not isinstance(reply.get("auto_approve"), bool):
        raise unreadable(AUTO)
    return {"autoApprove": reply["auto_approve"]}


ACTIONS: tuple[Action, ...] = (
    Action("{room}/skill-approve", frozenset({"name", "digest"}), _approve, ("skills",)),
    Action("{room}/skill-auto", frozenset({"on"}), _auto, ("skills",)),
)
