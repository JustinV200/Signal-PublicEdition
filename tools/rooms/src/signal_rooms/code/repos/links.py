"""Linked repos: the per-room file `code_repos.json` and its types.

File shape: {"v": 1, "mode_stamp", "repos": [{"id", "path", "remote", "remote_key",
"remote_name", "linked_at", "rules": {"shared", "branches", "folders", "exclude"}}]}.
`mode_stamp` is the mode agreement the repos' `shared` was chosen under (choices/); a file from
before it has none. Only the daemon writes the file; a module lock serialises its threads. Bad
data raises RepoError, a repo is never silently dropped, and patterns are re-validated on load.
"""

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, NamedTuple

from signal_rooms.checks import is_hex, is_int
from signal_rooms.choices import Agreement
from signal_rooms.code.repos.errors import RepoError
from signal_rooms.code.repos.patterns import (
    BUILTIN_EXCLUDES,
    MAX_PATTERNS,
    validate_branch,
    validate_folder,
    validate_pattern,
)
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir

LINKS_FILE_NAME = "code_repos.json"
LINKS_VERSION = 1
MAX_LINKED_REPOS = 64
_REPO_FIELDS = {"id", "path", "remote", "remote_key", "remote_name", "linked_at", "rules"}
# "builtin_exclude" is written for the UI only and ignored on load.
_RULE_FIELDS = {"shared", "branches", "folders", "exclude", "builtin_exclude"}
_lock = threading.Lock()


@dataclass(frozen=True)
class RepoRules:
    """What may leave the machine. None for branches/folders means every branch / the whole repo."""

    shared: bool = True
    branches: tuple[str, ...] | None = None
    folders: tuple[str, ...] | None = None
    exclude: tuple[str, ...] = ()


@dataclass(frozen=True)
class LinkedRepo:
    """One local clone linked to a room (`remote` has its credentials stripped)."""

    id: str
    path: str
    remote: str
    remote_key: str
    remote_name: str
    linked_at: int
    rules: RepoRules = RepoRules()

    def to_json(self) -> dict[str, Any]:
        """The JSON form; the rules also list the built-in excludes for the UI."""
        rules = self.rules
        return {
            "id": self.id,
            "path": self.path,
            "remote": self.remote,
            "remote_key": self.remote_key,
            "remote_name": self.remote_name,
            "linked_at": self.linked_at,
            "rules": {
                "shared": rules.shared,
                "branches": None if rules.branches is None else list(rules.branches),
                "folders": None if rules.folders is None else list(rules.folders),
                "exclude": list(rules.exclude),
                "builtin_exclude": list(BUILTIN_EXCLUDES),
            },
        }


def _list_of(value: Any, check: Callable[[Any], str], what: str) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > MAX_PATTERNS:
        raise RepoError(f"{what} must be a list of at most {MAX_PATTERNS}")
    return tuple(dict.fromkeys(check(item) for item in value))


def rules_from_json(data: Any) -> RepoRules:
    """Build and validate rules from JSON; RepoError on an unknown key or a bad value."""
    if not isinstance(data, dict) or not set(data) <= _RULE_FIELDS:
        raise RepoError("the sharing rules have an unknown field")
    shared = data.get("shared", True)
    if not isinstance(shared, bool):
        raise RepoError("shared must be true or false")
    branches, folders = data.get("branches"), data.get("folders")
    return RepoRules(
        shared,
        None if branches is None else _list_of(branches, validate_branch, "branches"),
        None if folders is None else _list_of(folders, validate_folder, "folders"),
        _list_of(data.get("exclude", []), validate_pattern, "exclude"),
    )


def _repo_from_json(item: Any) -> LinkedRepo:
    if not isinstance(item, dict) or set(item) != _REPO_FIELDS:
        raise RepoError(f"{LINKS_FILE_NAME} has a repo with the wrong fields")
    texts = ("path", "remote", "remote_key", "remote_name")
    if not all(isinstance(item[name], str) and item[name] for name in texts):
        raise RepoError(f"{LINKS_FILE_NAME} has a repo with bad text fields")
    if not is_hex(item["id"], 16) or not is_int(item["linked_at"]):
        raise RepoError(f"{LINKS_FILE_NAME} has a repo with a bad id or time")
    return LinkedRepo(
        item["id"],
        item["path"],
        item["remote"],
        item["remote_key"],
        item["remote_name"],
        item["linked_at"],
        rules_from_json(item["rules"]),
    )


class LinksFile(NamedTuple):
    """What `code_repos.json` holds."""

    repos: list[LinkedRepo]
    mode_stamp: str | None


def unshared(repos: list[LinkedRepo]) -> list[LinkedRepo]:
    """`repos` with sharing off; branches, folders and excludes stay."""
    return [replace(repo, rules=replace(repo.rules, shared=False)) for repo in repos]


def load_links(state_dir: Path, room_id: str) -> list[LinkedRepo]:
    """The repos as stored; `[]` when there is no file. Who sends anything reads them through
    `links_in_force` instead.

    Raises:
        RepoError: as `load_links_file`.
    """
    return load_links_file(state_dir, room_id).repos


def load_links_file(state_dir: Path, room_id: str) -> LinksFile:
    """The room's links file; no repos and no stamp when there is none.

    Raises:
        RepoError: Unreadable file, bad JSON, wrong version, unknown key or bad field.
    """
    path = room_state_dir(state_dir, room_id) / LINKS_FILE_NAME
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError:
        return LinksFile([], None)
    except (OSError, ValueError) as error:
        raise RepoError(f"can't read {LINKS_FILE_NAME}: {error}") from error
    if (
        not isinstance(data, dict)
        or set(data) - {"mode_stamp"} != {"v", "repos"}
        or data["v"] != LINKS_VERSION
    ):
        raise RepoError(f"{LINKS_FILE_NAME} isn't version {LINKS_VERSION}")
    stamp = data.get("mode_stamp")
    if stamp is not None and not is_hex(stamp, 64):
        raise RepoError(f"{LINKS_FILE_NAME} has a bad mode_stamp")
    if not isinstance(data["repos"], list):
        raise RepoError(f"{LINKS_FILE_NAME} has no repos list")
    return LinksFile([_repo_from_json(item) for item in data["repos"]], stamp)


def save_links(state_dir: Path, room_id: str, file: LinksFile) -> None:
    """Write the room's links file (owner-only, atomic).

    Raises:
        RepoError: More than MAX_LINKED_REPOS.
        OSError: The file couldn't be written.
    """
    if len(file.repos) > MAX_LINKED_REPOS:
        raise RepoError(f"a room can link at most {MAX_LINKED_REPOS} repos")
    path = room_state_dir(state_dir, room_id) / LINKS_FILE_NAME
    repos = [repo.to_json() for repo in file.repos]
    data = {"v": LINKS_VERSION, "mode_stamp": file.mode_stamp, "repos": repos}
    write_json_atomic(path, data)


def modify_links(
    state_dir: Path,
    room_id: str,
    change: Callable[[list[LinkedRepo]], list[LinkedRepo]],
    agreement: Agreement | None = None,
) -> list[LinkedRepo]:
    """Load, apply `change` and save under the lock; returns the saved list.

    With an `agreement`, repos shared under another one are turned off before `change`, and the
    file is saved under this one. Without one the stored stamp stays.
    """
    with _lock:
        repos, stamp = load_links_file(state_dir, room_id)
        if agreement is not None:
            if stamp != agreement.mode:
                repos = unshared(repos)
            stamp = agreement.mode
        repos = change(repos)
        save_links(state_dir, room_id, LinksFile(repos, stamp))
        return repos


def swap_links_file(state_dir: Path, room_id: str, was: LinksFile, now: LinksFile) -> bool:
    """Save `now` if the file still holds `was`; returns whether it did.

    Raises:
        RepoError: the file can't be read.
        OSError: it couldn't be written.
    """
    with _lock:
        if load_links_file(state_dir, room_id) != was:
            return False
        save_links(state_dir, room_id, now)
        return True
