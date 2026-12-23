"""One ask from start to answer: check, build the folder, run the agent, clean up.

Part of code/ask. Runs on the service's thread. Every check happens here, on the answering
machine, since the question may have waited in the queue.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_rooms.choices import agreed
from signal_rooms.code.ask.clean import clean_answer, drop_hidden
from signal_rooms.code.ask.model import (
    ASK_MODE,
    BRANCH_NOT_SHARED,
    DONE,
    MAX_RAW_ANSWER_CHARS,
    NAME_REPO,
    NO_ANSWER,
    NO_REPO,
    SHARING_OFF,
    SOME_LEFT_OUT,
    TIMED_OUT,
    WORKING,
    Ask,
    Outcome,
    Refused,
)
from signal_rooms.code.ask.strip import strip_paths
from signal_rooms.code.ask.tree import (
    new_folder,
    remove_folder,
    select_files,
    write_tree,
)
from signal_rooms.code.repos import LinkedRepo, is_shared, links_in_force
from signal_rooms.code.snapshot import (
    FilteredTree,
    Skipped,
    SnapshotError,
    build_filtered_tree,
)
from signal_rooms.log.rules import MODE_LEVELS
from signal_rooms.sync import OpenRoom, SyncEngine

logger = logging.getLogger(__name__)

POLL_S = 2.0
ANSWER_LIMIT_S = 20 * 60


@dataclass
class JobDeps:
    """What a job works with. `sessions` has start_request and request_result."""

    engine: SyncEngine
    state_dir: Path
    sessions: Any
    clock: Callable[[], float] = time.monotonic
    poll_s: float = POLL_S
    limit_s: float = ANSWER_LIMIT_S


@dataclass(frozen=True)
class Source:
    """What an answer was made from. `stamp` is the mode agreement its repo was shared under;
    `path` and `linked_at` name the clone, since another clone of the remote has the same id."""

    repo: str
    path: str
    linked_at: int
    branch: str
    paths: tuple[str, ...]
    stamp: str | None


def _allowed_room(deps: JobDeps, ask: Ask) -> OpenRoom:
    """The room, if the asker may still ask and we may still answer."""
    room = deps.engine.rooms.get(ask.room)
    if room is None or room.index_status != "member" or not room.content_open():
        raise Refused(SHARING_OFF)
    for mode in (room.mode_of(ask.sender), room.own_mode()):
        if mode is None or MODE_LEVELS[mode] < MODE_LEVELS[ASK_MODE]:
            raise Refused(SHARING_OFF)
    return room


def _shared_repos(deps: JobDeps, room_id: str) -> tuple[str | None, list[LinkedRepo]]:
    """The repos shared now, and the mode agreement they were judged by."""
    with agreed(deps.engine, room_id) as agreement:
        repos = links_in_force(deps.state_dir, room_id, agreement)
    stamp = None if agreement is None else agreement.mode
    return stamp, [repo for repo in repos if repo.rules.shared]


def _pick_repo(deps: JobDeps, ask: Ask) -> tuple[str | None, LinkedRepo]:
    """The named repo, or the only shared one. Only this room's links are ever looked at."""
    stamp, repos = _shared_repos(deps, ask.room)
    if ask.repo is not None:
        repos = [repo for repo in repos if repo.id == ask.repo]
    if not repos:
        raise Refused(NO_REPO)
    if len(repos) > 1:
        raise Refused(NAME_REPO)
    return stamp, repos[0]


def _current_tree(repo: LinkedRepo) -> FilteredTree:
    try:
        tree = build_filtered_tree(repo)
    except SnapshotError as error:
        # Plain words in our log, no traceback: the repo's state or settings, not a bug.
        logger.warning("ask: repo %s: %s", repo.id, error)
        raise Refused(NO_ANSWER) from error
    if isinstance(tree, Skipped):
        raise Refused(BRANCH_NOT_SHARED if tree.reason == "branch not shared" else NO_REPO)
    return tree


def still_shared(deps: JobDeps, room_id: str, source: Source) -> bool:
    """Whether what an answer was made from may still be sent: the same agreement, the repo still
    shared, and no file of it left out by the rules since.

    Raises:
        RepoError: the links file is unreadable or invalid.
    """
    stamp, repos = _shared_repos(deps, room_id)
    repo = next((r for r in repos if r.id == source.repo), None)
    if repo is None or stamp != source.stamp:
        return False
    if (repo.path, repo.linked_at) != (source.path, source.linked_at):
        return False
    return all(is_shared(repo, source.branch, path) for path in source.paths)


def _check_still_shared(deps: JobDeps, ask: Ask, source: Source) -> None:
    """Read the rules again: the member may have excluded or unshared something meanwhile."""
    if not still_shared(deps, ask.room, source):
        logger.warning("ask: the sharing rules changed while the question was being answered")
        raise Refused(NO_ANSWER)


def _start(deps: JobDeps, ask: Ask, room: OpenRoom, folder: Path) -> tuple[str, str]:
    """Start the read-only agent on `folder`. Sessions frames the question as untrusted."""
    args = {
        "room": ask.room,
        "from_member": ask.sender,
        "text": ask.question,
        "read_only": True,
        "folder": str(folder),
    }
    with room.lock:
        model = room.view.current().settings.get("model")
    if model:
        args["model"] = model
    return deps.sessions.start_request(args)


def _wait(deps: JobDeps, ask: Ask, agent: tuple[str, str], stop: threading.Event) -> str:
    """Poll for the agent's raw answer; give up after `limit_s` or when we are stopping."""
    deadline = deps.clock() + deps.limit_s
    while not stop.wait(deps.poll_s):
        result = deps.sessions.request_result(ask.room, *agent)
        if result["state"] == DONE:
            return result["text"]
        if result["state"] != WORKING:
            logger.warning("ask: the agent failed: %s", result.get("error"))
            raise Refused(NO_ANSWER)
        if deps.clock() >= deadline:
            # Sessions can't cancel it; it loses its files when we delete the folder.
            raise Refused(TIMED_OUT)
    raise Refused(NO_ANSWER)


def _outcome(raw: str, folder: Path, left_out: bool) -> Outcome:
    """The answer as it may be sent: no local path, cleaned, capped.

    Raises:
        Refused: the raw answer is absurdly large. Refused whole, since a cut could halve a path.
    """
    if len(raw) > MAX_RAW_ANSWER_CHARS:
        logger.warning("ask: the answer was too large (%d characters)", len(raw))
        raise Refused(NO_ANSWER)
    # Hidden characters go first: one inside a path would keep it from being recognised.
    text = strip_paths(drop_hidden(raw), folder)
    if left_out:
        text = f"{SOME_LEFT_OUT}\n{text}"  # first, so the size cap never cuts it
    text, truncated = clean_answer(text)
    return Outcome(DONE, text, None, truncated)


def answer(deps: JobDeps, ask: Ask, stop: threading.Event) -> tuple[Outcome, Source]:
    """Run one ask: the outcome and what it was made from.

    The temporary folder is gone (or left to the sweep) when this returns.

    Raises:
        Refused: a fixed word for the asker.
        Exception: anything else; the caller logs it and says only that there is no answer.
    """
    room = _allowed_room(deps, ask)
    stamp, repo = _pick_repo(deps, ask)
    tree = _current_tree(repo)
    files, left_out = select_files(repo, tree)
    paths = tuple(item.path for item in files)
    source = Source(repo.id, repo.path, repo.linked_at, tree.branch, paths, stamp)
    folder = new_folder(deps.state_dir)
    try:
        # The agent sees only this subfolder; the batch scratch file sits beside it.
        shared = folder / "tree"
        write_tree(Path(repo.path), files, shared)
        _check_still_shared(deps, ask, source)
        raw = _wait(deps, ask, _start(deps, ask, room, shared), stop)
    finally:
        remove_folder(folder)
    # A kick, a mode drop, an unlink or a new exclude while it ran drops the answer.
    _allowed_room(deps, ask)
    _check_still_shared(deps, ask, source)
    return _outcome(raw, folder, left_out), source
