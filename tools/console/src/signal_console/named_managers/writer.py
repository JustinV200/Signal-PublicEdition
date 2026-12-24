"""Change .state/named-managers.json: the console is its only writer.

Every good write also leaves the same content beside it as the last good copy. A damaged file
is never written over by a save or a delete, since new ids would orphan every manager's agent:
only `restore_last_good` replaces it, keeping a dated copy.
"""

import logging
import secrets
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_jsonstate import StateFileError, state_lock, write_json_atomic

from signal_console.models import is_model
from signal_console.named_managers.fields import (
    FILE_VERSION,
    KEYS,
    MAX_MANAGERS,
    instructions_problem,
    name_problem,
    repo_problem,
)
from signal_console.named_managers.reader import read_managers

LAST_GOOD_SUFFIX = "last-good"
UNREADABLE_SUFFIX = "unreadable"
ID_BYTES = 4  # 8 hex digits
IN_USE = "The file with your named managers is in use. Try again in a moment."
DAMAGED = (
    "The file with your named managers is damaged, so nothing was changed. "
    "Restore the last good copy first."
)

log = logging.getLogger(__name__)


class ManagerError(ValueError):
    """A value a manager can't have; str() is for the page."""


class ManagerRefused(ValueError):  # noqa: N818 (names an outcome, as the route answers it)
    """A good request that can't be done now; str() is for the page."""


def save_manager(path: Path, fields: dict[str, Any], *, lock: Path) -> dict[str, Any]:
    """Add a manager (no id, or a null one) or replace the one with that id.

    Args:
        path: The settings file.
        fields: `{id?, name, model, repo, instructions}`, unchecked from the request.
        lock: Held while the file is read and written.

    Returns:
        The manager as stored, its name trimmed.

    Raises:
        ManagerError: A key or value isn't allowed.
        ManagerRefused: The name is taken, the id unknown, the list full, or the file unreadable.
        signal_jsonstate.StateFileError: The lock couldn't be taken or the file written.
    """
    manager = _checked(fields)
    with state_lock(lock):
        managers = _read(path)
        manager_id = fields.get("id")
        if manager_id is None:
            if len(managers) >= MAX_MANAGERS:
                raise ManagerRefused(f"You have {MAX_MANAGERS} already. Delete one first.")
            index = len(managers)
            manager_id = _new_id({other["id"] for other in managers})
        else:
            index = _index_of(managers, manager_id)
        _check_name_is_free(managers, manager["name"], manager_id)
        saved = {"id": manager_id, **manager}
        managers[index : index + 1] = [saved]
        _write(path, managers)
    return saved


def delete_manager(path: Path, manager_id: object, *, lock: Path) -> None:
    """Remove the manager with this id.

    Raises:
        ManagerRefused: There is no such manager, or the file is unreadable.
        signal_jsonstate.StateFileError: The lock couldn't be taken or the file written.
    """
    with state_lock(lock):
        managers = _read(path)
        del managers[_index_of(managers, manager_id)]
        _write(path, managers)


def has_last_good(path: Path) -> bool:
    """Whether there is a readable last good copy of the file at `path`."""
    try:
        return _read_last_good(path) is not None
    except OSError:
        return False


def restore_last_good(
    path: Path, *, lock: Path, clock: Callable[[], datetime] = datetime.now
) -> bool:
    """Replace a damaged file with the last good copy, or with an empty list when there is none.

    The damaged file is kept beside it under a dated name.

    Returns:
        True when the last good copy came back (ids kept), False when the list starts empty.

    Raises:
        ManagerRefused: The file isn't damaged, or a file is in use.
        signal_jsonstate.StateFileError: The lock couldn't be taken or the file written.
    """
    with state_lock(lock):
        try:
            read_managers(path)
        except ValueError:
            pass
        except OSError as error:
            raise ManagerRefused(IN_USE) from error
        else:
            raise ManagerRefused("The file isn't damaged, so there's nothing to restore.")
        try:
            saved = _read_last_good(path)
            # A copy, so the file is never missing (which would read as "no managers").
            stamp = clock().strftime("%Y-%m-%d-%H%M%S")
            _beside(path, f"{UNREADABLE_SUFFIX}-{stamp}").write_bytes(path.read_bytes())
        except OSError as error:
            raise ManagerRefused(IN_USE) from error
        _write(path, saved or [])
    return saved is not None


def _checked(fields: dict[str, Any]) -> dict[str, Any]:
    """The four values to store, or ManagerError."""
    if not set(fields) <= KEYS or not KEYS - {"id"} <= set(fields):
        raise ManagerError("Send name, model, repo and instructions, and id to change one.")
    name = fields["name"].strip() if isinstance(fields["name"], str) else fields["name"]
    model, repo, instructions = fields["model"], fields["repo"], fields["instructions"]
    problem = name_problem(name) or repo_problem(repo) or instructions_problem(instructions)
    if problem is None and model is not None and not is_model(model):
        problem = "That model isn't one Signal can use. Pick it from the list."
    if problem is not None:
        raise ManagerError(problem)
    return {"name": name, "model": model, "repo": repo, "instructions": instructions}


def _read(path: Path) -> list[dict[str, Any]]:
    try:
        return read_managers(path)
    except ValueError as error:
        raise ManagerRefused(DAMAGED) from error
    except OSError as error:
        raise ManagerRefused(IN_USE) from error


def _read_last_good(path: Path) -> list[dict[str, Any]] | None:
    """The last good copy's managers; None when it is missing or damaged."""
    copy = _beside(path, LAST_GOOD_SUFFIX)
    try:
        return read_managers(copy) if copy.exists() else None
    except ValueError:
        return None


def _write(path: Path, managers: list[dict[str, Any]]) -> None:
    content = {"version": FILE_VERSION, "managers": managers}
    write_json_atomic(path, content)
    try:
        write_json_atomic(_beside(path, LAST_GOOD_SUFFIX), content)
    except StateFileError as error:
        # The change itself is saved, so it isn't reported as failed.
        log.warning("couldn't update the named managers' last good copy: %s", error)


def _beside(path: Path, suffix: str) -> Path:
    return path.with_name(f"{path.stem}.{suffix}{path.suffix}")


def _index_of(managers: list[dict[str, Any]], manager_id: object) -> int:
    for index, manager in enumerate(managers):
        if manager["id"] == manager_id:
            return index
    raise ManagerRefused("That manager isn't there any more. Reload the page.")


def _check_name_is_free(managers: list[dict[str, Any]], name: str, manager_id: str) -> None:
    wanted = name.casefold()
    for other in managers:
        if other["id"] != manager_id and other["name"].casefold() == wanted:
            raise ManagerRefused(
                f'Another one is already called "{other["name"]}". Pick a new name.'
            )


def _new_id(taken: set[str]) -> str:
    while (manager_id := secrets.token_hex(ID_BYTES)) in taken:
        pass
    return manager_id
