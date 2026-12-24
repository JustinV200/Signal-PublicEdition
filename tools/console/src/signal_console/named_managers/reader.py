"""Read .state/named-managers.json. Anything wrong anywhere makes the whole file unreadable."""

import json
from pathlib import Path
from typing import Any

from signal_jsonstate import read_bytes_retrying

from signal_console.named_managers.fields import (
    FILE_VERSION,
    ID_PATTERN,
    KEYS,
    MAX_MANAGERS,
    instructions_problem,
    name_problem,
    repo_problem,
)


def read_managers(path: Path) -> list[dict[str, Any]]:
    """The stored managers, in the file's order. A missing file holds none.

    Args:
        path: The settings file (or its last good copy).

    Returns:
        One `{id, name, model, repo, instructions}` per manager.

    Raises:
        ValueError: The file is damaged.
        OSError: It couldn't be read (in use, say).
    """
    try:
        raw = read_bytes_retrying(path)
    except FileNotFoundError:
        return []
    try:
        data = json.loads(raw)
    except RecursionError as error:
        raise ValueError("the file is nested too deep") from error
    if not isinstance(data, dict) or set(data) != {"version", "managers"}:
        raise ValueError("the file doesn't hold a version and managers")
    managers = data["managers"]
    if type(data["version"]) is not int or data["version"] != FILE_VERSION:
        raise ValueError("the file's version isn't one this console knows")
    if not isinstance(managers, list) or len(managers) > MAX_MANAGERS:
        raise ValueError("managers isn't a list of an allowed size")
    if not all(_is_manager(manager) for manager in managers):
        raise ValueError("a manager in the file is malformed")
    ids = {manager["id"] for manager in managers}
    names = {manager["name"].casefold() for manager in managers}
    if len(ids) != len(managers) or len(names) != len(managers):
        raise ValueError("two managers in the file share an id or a name")
    return managers


def _is_manager(manager: object) -> bool:
    if not isinstance(manager, dict) or set(manager) != KEYS:
        return False
    model, manager_id = manager["model"], manager["id"]
    return (
        isinstance(manager_id, str)
        and ID_PATTERN.fullmatch(manager_id) is not None
        # Only the type: a model this version no longer offers mustn't damage the whole file.
        and (model is None or isinstance(model, str))
        and name_problem(manager["name"]) is None
        and repo_problem(manager["repo"]) is None
        and instructions_problem(manager["instructions"]) is None
    )
