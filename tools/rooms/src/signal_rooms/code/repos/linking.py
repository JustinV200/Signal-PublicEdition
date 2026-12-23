"""Link a local clone to a room, unlink it, and change its sharing rules.

Changing what may leave the machine is a human action: the routes behind these functions are
console-only. Widening needs our current agreement in the room; turning sharing off and
unlinking always work. A rule change stops bundles and answers at once, since both read the rules
again before anything leaves; nothing else happens here.
"""

import re
import time
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from signal_rooms.choices import Agreement, ChoiceRefused, check_agreed
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos.errors import RepoError
from signal_rooms.code.repos.in_force import links_in_force
from signal_rooms.code.repos.links import (
    MAX_LINKED_REPOS,
    LinkedRepo,
    modify_links,
    rules_from_json,
)
from signal_rooms.code.repos.remote_url import remote_key, repo_id, strip_credentials

_REMOTE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}")
_RULE_KEYS = ("shared", "branches", "folders", "exclude")


@dataclass(frozen=True)
class LinkTarget:
    """Where a link or rule change goes. `agreement` comes from `choices.agreed`: the one the
    request was made under."""

    state_dir: Path
    room_id: str
    agreement: Agreement | None


def _check_member(agreement: Agreement | None) -> None:
    """Raise RepoError unless we are in the room."""
    try:
        check_agreed(agreement)
    except ChoiceRefused as refusal:
        raise RepoError(str(refusal)) from refusal


def link_repo(
    target: LinkTarget,
    path: Path,
    remote_name: str = "origin",
    now: int | None = None,
    hold: Callable[[], AbstractContextManager[Agreement | None]] | None = None,
) -> LinkedRepo:
    """Link the clone at `path` to the room, keyed by its remote.

    git runs first, and it can be slow. A caller that isn't inside `agreed` passes `hold`, which
    enters it again for the save: the agreement must still be `target.agreement`.

    Raises:
        RepoError: We aren't in the room or can't tell yet, not an absolute folder or not a git
            clone, no such remote, a bad remote URL, the same remote already linked in this
            room, the cap reached, or the agreement changed meanwhile.
    """
    _check_member(target.agreement)
    if not _REMOTE_NAME.fullmatch(remote_name):
        raise RepoError("a remote name is 1 to 64 letters, digits, '.', '_' or '-'")
    if not path.is_absolute() or not path.is_dir():
        raise RepoError(f"{path} isn't an absolute folder")
    try:
        toplevel = Path(run_git(path, ["rev-parse", "--show-toplevel"]))
        url = run_git(toplevel, ["remote", "get-url", remote_name])
    except GitError as error:
        raise RepoError(f"no remote '{remote_name}' in {path} ({error})") from error
    safe_url = strip_credentials(url)
    key = remote_key(safe_url)
    repo = LinkedRepo(
        repo_id(key), str(toplevel), safe_url, key, remote_name, int(now or time.time())
    )

    def add(repos: list[LinkedRepo]) -> list[LinkedRepo]:
        clash = next((other for other in repos if other.remote_key == key), None)
        if clash:
            raise RepoError(f"this remote is already linked from {clash.path}")
        if len(repos) >= MAX_LINKED_REPOS:
            raise RepoError(f"a room can link at most {MAX_LINKED_REPOS} repos")
        return [*repos, repo]

    with hold() if hold else nullcontext(target.agreement) as agreement:
        if agreement != target.agreement:
            raise RepoError("your membership or mode changed while linking; try again")
        # Saves and announces a reset that is due before this write would cover it silently.
        links_in_force(target.state_dir, target.room_id, agreement)
        modify_links(target.state_dir, target.room_id, add, agreement)
    return repo


def _find(repos: list[LinkedRepo], repo_id_text: str) -> LinkedRepo:
    repo = next((item for item in repos if item.id == repo_id_text), None)
    if repo is None:
        raise RepoError(f"no linked repo {repo_id_text}")
    return repo


def unlink_repo(state_dir: Path, room_id: str, repo_id_text: str) -> None:
    """Remove a linked repo (the clone itself is untouched).

    Raises:
        RepoError: No linked repo has this id.
    """

    def remove(repos: list[LinkedRepo]) -> list[LinkedRepo]:
        found = _find(repos, repo_id_text)
        return [repo for repo in repos if repo is not found]

    modify_links(state_dir, room_id, remove)


def set_rules(target: LinkTarget, repo_id_text: str, changes: Mapping[str, Any]) -> LinkedRepo:
    """Change a repo's rules: keys shared, branches, folders, exclude (the member's own only).

    The built-in excludes always apply and aren't part of `exclude`.

    A change that sets `shared` to False works without an agreement, so it never has to wait.

    Raises:
        RepoError: Unknown repo, unknown key or a bad value, or (unless sharing is turned off)
            we aren't in the room or can't tell yet.
    """
    unknown = set(changes) - set(_RULE_KEYS)
    if unknown:
        raise RepoError(f"unknown rule {sorted(unknown)[0]!r}")
    agreement = None
    if changes.get("shared") is not False:
        _check_member(target.agreement)
        agreement = target.agreement
    updated: list[LinkedRepo] = []

    def change(repos: list[LinkedRepo]) -> list[LinkedRepo]:
        found = _find(repos, repo_id_text)
        current = found.to_json()["rules"]
        new = replace(found, rules=rules_from_json({**current, **changes}))
        updated.append(new)
        return [new if repo is found else repo for repo in repos]

    if agreement is not None:  # announces a reset that is due
        links_in_force(target.state_dir, target.room_id, agreement)
    modify_links(target.state_dir, target.room_id, change, agreement)
    return updated[0]
