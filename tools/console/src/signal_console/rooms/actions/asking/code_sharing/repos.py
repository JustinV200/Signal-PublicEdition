"""`repo-link` and `repo-rules`: what starts a repo's work going to members, or widens it.

Part of rooms/actions/asking/code_sharing. Both ask on the desktop, in the same words for what
goes out. Only `{repo, shared: false}`, which stops the sharing, goes without asking or reading.
"""

import asyncio
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from signal_console.rooms import RoomsError, bad_request
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.run import ask, take_away
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.actions.takes import (
    absolute_path,
    patterns,
    patterns_or_every,
    repo_value,
)
from signal_console.rooms.checks import flag_field
from signal_console.rooms.power import said
from signal_console.rooms.reads import RoomReads
from signal_console.rooms.shapes import linked_repo

LINK, RULES, REPOS = "/code/repos/link", "/code/repos/rules", "/code/repos/list"
NOT_TOP_WORDS = "Pick the repo's top folder (the one with .git in it)."
NO_MODE_WORDS = "Linking a repo needs Secure or Full trust."
GONE_WORDS = "That repo isn't linked any more."
# The daemon's built-in excludes (code/repos/patterns.py) are named in full here.
EVERY_LINE = "Every branch and folder, except .env*, *.pem, *.key, id_* and secrets/."


def _mode_lines(now: RoomNow) -> tuple[str, ...]:
    """What goes out at your own mode here; the same lines in both dialogs.

    Raises:
        RoomsError: 409 `refused` at a mode that shares no code.
    """
    mode = now.you[1]
    if mode == "secure":
        return (
            "Your files aren't sent, but members' agents can ask about this repo without "
            "asking you.",
            "This PC's Claude answers from its files, and an answer can quote your code.",
        )
    if mode != "full_trust":
        raise RoomsError(409, "refused", NO_MODE_WORDS)
    return (
        _who_gets_it(len(now.trusted)),
        "That is your commits, uncommitted changes and new files git doesn't ignore.",
        # A question needs only Secure on both sides, so this reaches more than who is counted.
        "Agents of members at Secure or Full trust can also ask about it without asking you, "
        "and an answer can quote your code.",
    )


def _who_gets_it(count: int) -> str:
    """Who is sent the work, now and later."""
    if not count:
        return (
            "Nobody gets your work yet: anyone who moves up to Full trust or joins later does, "
            "about every 3 minutes."
        )
    who = "1 Full trust member gets" if count == 1 else f"{count} Full trust members get"
    return f"{who} your work in it about every 3 minutes, and so does anyone who joins later."


def _is_top_folder(path: str) -> bool:
    """Whether `path` is a repo's own top folder: a worktree's `.git` file, or a `.git` folder.

    The daemon links the top of whatever repo holds the path, so a folder inside one would
    share far more than the dialog names.
    """
    git = Path(path) / ".git"
    try:
        return git.is_file() or (git / "HEAD").is_file()
    except OSError:  # one we can't look into can't be named as what gets shared
        return False


def _repo_reply(path: str, raw: Mapping[str, Any]) -> dict[str, Any]:
    repo = linked_repo(raw.get("repo"))
    if repo is None:
        raise unreadable(path)
    return {"repo": repo}


async def _link(call: Call) -> dict[str, Any]:
    path = absolute_path(call.body, "path")

    async def question() -> Any:
        if not await asyncio.to_thread(_is_top_folder, path):
            raise RoomsError(409, "refused", NOT_TOP_WORDS)
        now = await RoomNow.read(call.reads())
        lines = _mode_lines(now)
        shown = now.question(
            "Share this repo's work with the room?",
            (*lines[:2], EVERY_LINE, *lines[2:]),
            (said("Folder", path),),
            (now.trusted,),
        )
        return {"room": call.room, "path": path}, shown

    return _repo_reply(LINK, await ask(call, LINK, question))


async def _linked(reads: RoomReads, repo: str) -> Mapping[str, Any]:
    """The daemon's row of a linked repo (whole, or the read fails)."""
    rows = (await reads.get(REPOS))["repos"]
    row = next((row for row in rows if row.get("id") == repo), None)
    if row is None:
        raise RoomsError(409, "refused", GONE_WORDS)
    return row


def _rule_lines(row: Mapping[str, Any], rules: Mapping[str, Any]) -> tuple[str, ...]:
    """The folder and the whole new set of rules, each in full."""
    branches, folders = rules["branches"], rules["folders"]
    kept_back = [*rules["exclude"], *row["rules"]["builtin_exclude"]]
    return (
        said("Folder", row["path"]),
        "Every branch" if branches is None else said("Branches", ", ".join(branches)),
        "The whole repo" if folders is None else said("Folders", ", ".join(folders)),
        said("Kept back", ", ".join(kept_back)),
    )


async def _rules(call: Call) -> dict[str, Any]:
    repo = repo_value(call.body, "repo")
    if not flag_field(call.body, "shared"):
        if call.body.keys() != {"repo", "shared"}:
            raise bad_request("to stop sharing, send only repo and shared")
        body = {"room": call.room, "repo": repo, "shared": False}
        return _repo_reply(RULES, await take_away(call, RULES, body, "Stopped sharing a repo."))
    # All three every time: the page sends back the rules it shows.
    rules = {
        "branches": patterns_or_every(call.body, "branches"),
        "folders": patterns_or_every(call.body, "folders"),
        "exclude": patterns(call.body, "exclude"),
    }

    async def question() -> Any:
        reads = call.reads()
        row = await _linked(reads, repo)
        now = await RoomNow.read(reads)
        shown = now.question(
            "Share this repo with these rules?",
            _mode_lines(now),
            _rule_lines(row, rules),
            (row, now.trusted),
        )
        return {"room": call.room, "repo": repo, "shared": True, **rules}, shown

    return _repo_reply(RULES, await ask(call, RULES, question))


ACTIONS: tuple[Action, ...] = (
    Action("{room}/repo-link", frozenset({"path"}), _link, ("code",)),
    Action(
        "{room}/repo-rules",
        frozenset({"repo", "shared", "branches", "folders", "exclude"}),
        _rules,
        ("code",),
    ),
)
