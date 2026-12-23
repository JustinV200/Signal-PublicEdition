"""Start and end intents for the user's own agents, and report who else is on the same paths.

Part of announce/. This signs `intent` items, and only of the two shapes in code/intents. A room
takes part when it may post intents and one of its linked repos holds the folder.
"""

import logging
import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.chat import short_fingerprint
from signal_rooms.choices import agreed
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.intents import (
    Intent,
    IntentError,
    IntentRecord,
    active_intents,
    end_fields,
    overlaps,
    parse_intent,
    start_fields,
)
from signal_rooms.code.repos import LinkedRepo, RepoError, is_shared, links_in_force
from signal_rooms.code.share import ShareError, check_in_clone, worktree_of
from signal_rooms.content import ItemError
from signal_rooms.events import activity_lookup
from signal_rooms.membership.join import names_from_log
from signal_rooms.sync import OpenRoom, RoomContentApi, SyncEngine

log = logging.getLogger(__name__)

MAX_LIVE_PER_ROOM = 20
NOT_LINKED = "That folder isn't in a repo linked to one of your rooms."
# One start at a time, so two agents can't both pass the duplicate and limit checks.
_lock = threading.Lock()


class AnnounceError(Exception):
    """An intent was refused; the message is for people."""


@dataclass(frozen=True)
class Deps:
    """What announcing needs from the daemon."""

    engine: SyncEngine
    content: RoomContentApi
    state_dir: Path
    own_key: str
    clock: Callable[[], float] = time.time


def start_intents(deps: Deps, folder: str, paths: Sequence[str], task: str) -> list[dict]:
    """Post a start intent in every room that links the repo holding `folder`.

    Returns:
        A row per such room: `{"room", "intent", "overlaps"}` or `{"room", "refused"}`.

    Raises:
        AnnounceError: no room links the folder's repo, or every one of them refused.
    """
    top = _top(folder)
    rows = []
    with _lock:
        for room in deps.engine.rooms.all():
            if not deps.content.can_post(room.room_id, "intent"):
                continue
            try:
                row = _start_in(deps, room, top, paths, task)
            except (AnnounceError, GitError, IntentError, ItemError, OSError) as error:
                log.warning("announce: room %s: %s", room.room_id, error)
                row = {"room": room.room_id, "refused": _words(error)}
            if row:
                rows.append(row)
    if not rows:
        raise AnnounceError(NOT_LINKED)
    if all("refused" in row for row in rows):
        raise AnnounceError(rows[0]["refused"])
    return rows


def end_intents(deps: Deps, hashes: Sequence[str]) -> dict:
    """End those of our own starts named in `hashes`; an ended one counts as ended.

    Returns:
        `{"ended": [...], "unknown": [...]}`; someone else's or a missing hash is unknown.
    """
    ended: set[str] = set()
    with _lock:
        for room in deps.engine.rooms.all():
            own = [
                (record.hash, fields)
                for record, fields in deps.content.accepted(room.room_id, "intent")
                if record.author == deps.own_key
            ]
            done = {fields.get("start") for _, fields in own if fields.get("intent") == "end"}
            for item, fields in own:
                if item not in hashes or fields.get("intent") != "start":
                    continue
                if item in done or _post_end(deps, room.room_id, item):
                    ended.add(item)
    return {
        "ended": [item for item in hashes if item in ended],
        "unknown": [item for item in hashes if item not in ended],
    }


def _post_end(deps: Deps, room_id: str, start: str) -> bool:
    """Post the end of `start`; False (logged) when the room won't take it now."""
    if not deps.content.can_post(room_id, "intent"):
        return False
    try:
        deps.content.post(room_id, "intent", end_fields(start))
    except (ItemError, OSError) as error:
        log.warning("announce: can't end %s: %s", start, error)
        return False
    return True


def _words(error: Exception) -> str:
    """The refusal a person sees; git and disk errors hold local paths, so are reworded."""
    if isinstance(error, GitError | OSError):
        return "Couldn't check that folder."
    return str(error)


def _is_remote(path: str) -> bool:
    return path[:2].replace("\\", "/") == "//"


def _top(folder: str) -> Path:
    """The nearest folder at or above `folder` that holds `.git`. A network or device path is
    refused before anything touches it."""
    if _is_remote(folder) or "\0" in folder or not Path(folder).is_absolute():
        raise AnnounceError("Give the full path of a folder on this PC.")
    try:
        real = os.path.realpath(folder, strict=True)
    except OSError as error:
        raise AnnounceError("There is no such folder.") from error
    if _is_remote(real):
        raise AnnounceError("Give the full path of a folder on this PC.")
    path = Path(real)
    top = next((p for p in (path, *path.parents) if os.path.lexists(p / ".git")), None)
    if top is None:
        raise AnnounceError(NOT_LINKED)
    return top


def _linked(deps: Deps, room_id: str, top: Path) -> LinkedRepo | None:
    """The room's linked repo that `top` is the clone or a proven worktree of. A room whose links
    can't be read counts as not linking it: it may well be unrelated to this folder."""
    try:
        with agreed(deps.engine, room_id) as agreement:
            repos = links_in_force(deps.state_dir, room_id, agreement)
    except RepoError as error:
        log.warning("announce: room %s: %s", room_id, error)
        return None
    wanted = os.path.normcase(top)
    same = (r for r in repos if os.path.normcase(os.path.realpath(r.path)) == wanted)
    return next(same, None) or worktree_of(top, repos)


def _is_hidden(repo: LinkedRepo, branch: str, top: Path, path: str) -> bool:
    """Whether the sharing rules keep `path` here: by its path in `top`, and, for a worktree
    inside the clone, by its path from the clone too (the same rule as share_file)."""
    if not is_shared(repo, branch, path):
        return True
    try:
        check_in_clone(repo, top, top / path)
    except ShareError:
        return True
    return False


def _start_in(
    deps: Deps, room: OpenRoom, top: Path, paths: Sequence[str], task: str
) -> dict | None:
    """This room's row, or None when it doesn't link the repo."""
    repo = _linked(deps, room.room_id, top)
    if repo is None:
        return None
    branch = run_git(top, ["symbolic-ref", "--short", "-q", "HEAD"], ok_codes=(0, 1))
    if not branch:
        raise AnnounceError("Check out a branch first.")
    hidden = [p for p in paths if _is_hidden(repo, branch, top, p.removesuffix("/"))]
    if hidden:
        raise AnnounceError(
            "Your sharing rules keep these on this PC, so they aren't announced: "
            + ", ".join(hidden)
        )
    fields = start_fields(repo.id, branch, paths, task)
    now = int(deps.clock())
    new = parse_intent(IntentRecord(deps.own_key, "", now, fields))
    assert isinstance(new, Intent)
    active = _active(deps, room, now)
    mine = [intent for intent in active if intent.author == deps.own_key]
    item = next((i.hash for i in mine if _same_work(i, new)), None)
    if item is None:
        if len(mine) >= MAX_LIVE_PER_ROOM:
            raise AnnounceError("End an earlier task first.")
        item = deps.content.post(room.room_id, "intent", fields).hash
    return {"room": room.room_id, "intent": item, "overlaps": _overlap_rows(room, new, active)}


def _same_work(first: Intent, second: Intent) -> bool:
    return (first.repo, first.branch, sorted(first.paths), first.task) == (
        second.repo,
        second.branch,
        sorted(second.paths),
        second.task,
    )


def _active(deps: Deps, room: OpenRoom, now: int) -> list[Intent]:
    """The room's live intents, every member's."""

    def accepted(item_type: str) -> list:
        return deps.content.accepted(room.room_id, item_type)

    with room.lock:
        state = room.view.current()
    records = [
        IntentRecord(record.author, record.hash, record.body["ts"], fields)
        for record, fields in accepted("intent")
    ]
    lookup = activity_lookup(deps.state_dir, room.room_id, state, deps.own_key, accepted)
    return active_intents(records, now, lookup)


def _overlap_rows(room: OpenRoom, new: Intent, active: list[Intent]) -> list[dict]:
    """Who else is on these paths. Names and task text are other members' words."""
    names = names_from_log(room)
    return [
        {
            "member": w.other.author,
            "name": names.get(w.other.author) or short_fingerprint(w.other.author),
            "paths": list(w.shared),
            "task": w.other.task,
        }
        for w in overlaps(new, active)
    ]
