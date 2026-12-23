"""`share-review`, `share-answer` and `share-refuse-all`: files agents here ask to share.

Part of rooms/actions/asking/code_sharing. A yes counts only for a file this server handed to a
page whole, by its hash, and then asks on the desktop. A no reads nothing and never asks.
"""

from collections.abc import Mapping
from functools import partial
from pathlib import PureWindowsPath
from typing import Any

from signal_console.rooms import RoomsError, hex_field
from signal_console.rooms.actions.asking.code_sharing.share_bytes import (
    CHUNK_BYTES,
    SharedFile,
    changed,
)
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.run import ask, take_away
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.actions.takes import id_value
from signal_console.rooms.checks import flag_field
from signal_console.rooms.errors import GONE_SHARE_WORDS
from signal_console.rooms.power import is_plain, said
from signal_console.rooms.reads import RoomReads
from signal_console.rooms.shapes import waiting_share

PENDING, ANSWER, REPOS = "/code/share/pending", "/code/share/answer", "/code/repos/list"
NOT_SHOWN_WORDS = "Look at the file first."

_share_id = partial(hex_field, length=32)


async def _waiting(reads: RoomReads, share: str) -> Mapping[str, Any]:
    """The daemon's row of a waiting file."""
    rows = (await reads.get(PENDING))["pending"]
    row = next((row for row in rows if row.get("id") == share), None)
    if row is None:
        raise RoomsError(409, "refused", GONE_SHARE_WORDS)
    return row


def _plain_text(data: bytes) -> str | None:
    """The file as text, or None when a page couldn't show all of it as it is."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return text if is_plain(text) else None


async def _review(call: Call) -> dict[str, Any]:
    share = _share_id(call.body, "share")
    row = await _waiting(call.reads(), share)
    size = row["size"]
    shared = SharedFile(call.service, call.room, share)
    if size > CHUNK_BYTES:  # only the hash: the page gets the bytes by saving them
        head = await shared.read(0, 1)
        if (head.offset, head.size) != (0, size):
            raise changed()
        return {**waiting_share(row), "sha256": head.sha256, "text": None}
    chunks = [chunk async for chunk in shared.chunks()]
    data, sha256 = b"".join(chunk.data for chunk in chunks), chunks[0].sha256
    if len(data) != size:
        raise changed()
    text = _plain_text(data)
    if text is not None:
        call.service.shown_shares.opened(call.room or "", share, sha256)
    return {**waiting_share(row), "sha256": sha256, "text": text}


async def _repo_name(reads: RoomReads, repo: object) -> object:
    """The linked folder's name, or the daemon's id for it when it can't be found."""
    answer = await reads.maybe(REPOS)
    rows = answer.value["repos"] if answer.value else []
    row = next((row for row in rows if row.get("id") == repo), None)
    return PureWindowsPath(row["path"]).name if row else repo


async def _allow(call: Call, share: str) -> None:
    sha256 = id_value(call.body, "sha256")
    if not call.service.shown_shares.is_shown(call.room or "", share, sha256):
        raise RoomsError(409, "not_shown", NOT_SHOWN_WORDS)

    async def question() -> Any:
        reads = call.reads()
        row = await _waiting(reads, share)
        repo = await _repo_name(reads, row.get("repo"))
        now = await RoomNow.read(reads)
        fixed = (
            "Every Full trust member gets a copy in the room's folder "
            f"({len(now.trusted)} now), and so does anyone who joins later.",
            f"Size: {row['size']} bytes",
            f"Sha256: {sha256}",
        )
        theirs = (
            said("File", row.get("name")),
            said("From", row.get("source")),
            said("Repo", repo),
            said("Branch", row.get("branch")),
            said("Asked by (the agent's own word)", row.get("agent")),
        )
        shown = now.question(
            "Share this file with everyone in the room?", fixed, theirs, (row, now.trusted)
        )
        return {"room": call.room, "id": share, "allow": True, "sha256": sha256}, shown

    await ask(call, ANSWER, question)


async def _answer(call: Call) -> dict[str, Any]:
    share = _share_id(call.body, "share")
    if flag_field(call.body, "allow"):
        await _allow(call, share)
    else:
        body = {"room": call.room, "id": share, "allow": False}
        await take_away(call, ANSWER, body, "Refused a waiting file.")
    return {}


async def _refuse_all(call: Call) -> dict[str, Any]:
    rows = (await call.reads().get(PENDING))["pending"]
    refused = failed = 0
    for row in rows:
        try:
            await take_back(call, ANSWER, {"room": call.room, "id": row["id"], "allow": False})
            refused += 1
        except RoomsError:  # counted and told; a lost answer mustn't keep the rest waiting
            failed += 1
    call.record("changed", f"Refused {refused} of {len(rows)} waiting files.")
    return {"refused": refused, "failed": failed}


ACTIONS: tuple[Action, ...] = (
    Action("{room}/share-review", frozenset({"share"}), _review),
    Action(
        "{room}/share-answer",
        frozenset({"share", "allow", "sha256"}),
        _answer,
        ("shares", "files", "head"),
    ),
    Action("{room}/share-refuse-all", frozenset(), _refuse_all, ("shares", "head")),
)
