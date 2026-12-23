"""room_sandbox: the owner's shell sandbox as a room session gets it.

Only keys listed here are carried, so one that a later CLI adds can't open a room's sandbox
unseen; the rest are dropped and logged by name. The README says why for every key of CLI
2.1.354. A room's sandbox never asks either: the CLI's sandbox questions aren't tool calls, so
no hook sees them, and in a room the wrong side could be asking. What would ask is refused.
"""

import re
from pathlib import Path
from typing import Any

from claude_sessions.agents.claude.rooms.restrictions import log_left_behind
from claude_sessions.agents.claude.rooms.values import (
    json_list,
    json_object,
    literal_folder,
    strings,
)

# A sandbox path that doesn't depend on the settings file's folder.
_ABSOLUTE_PATH = re.compile(r"[/\\~]|[A-Za-z]:")
# The keys carried as they are, by the part they're in ("" is the sandbox itself).
_CARRIED = {
    "": ("enabled", "failIfUnavailable"),
    "network": ("covers", "allowedDomains", "deniedDomains", "allow", "deny"),
    "filesystem": ("allow", "allowRead", "allowWrite", "deny", "denyRead", "denyWrite"),
}
# The keys carried in another form by the functions below, so they aren't logged as dropped.
_CHANGED = {
    "": (
        "network",
        "filesystem",
        "credentials",
        "autoAllowBashIfSandboxed",
        "allowUnsandboxedCommands",
        "limits",
    ),
    "network": ("ask", "strictAllowlist"),
    "filesystem": ("ask",),
    "credentials": ("preset", "files", "envVars"),
}
# The owner's own proxy replaces the CLI's, the one that checks hosts against the allow list.
_PROXY_KEYS = ("httpProxyPort", "socksProxyPort")
# What only means something in an entry that asks.
_ASK_ONLY = ("yesLasts", "yesCovers")


def room_sandbox(sandbox: dict[str, Any], folder: Path, path: Path) -> dict[str, Any]:
    """The `sandbox` setting for a room session; empty when the owner has none.

    Args:
        sandbox: The owner's setting.
        folder: Their Claude config folder, which relative paths start from.
        path: Their settings file, for error texts.

    Raises:
        ValueError: A part of it is malformed, so a guard might be missing.
    """
    if not sandbox:
        return {}
    carried = _known(sandbox, "")
    if sandbox.get("limits") == "all":  # "network" would open the files.
        carried["limits"] = "all"
    # Each shell call must reach the approval gate, which logs what room full auto lets through,
    # and none may leave the sandbox: when it can't start, the CLI refuses every shell call.
    carried |= {"autoAllowBashIfSandboxed": False, "allowUnsandboxedCommands": False}
    carried["network"] = _network(sandbox.get("network", {}), path)
    if "filesystem" in sandbox:
        given = json_object(sandbox["filesystem"], "sandbox.filesystem", path)
        carried["filesystem"] = _filesystem(given, folder, path)
    if "credentials" in sandbox:
        given = json_object(sandbox["credentials"], "sandbox.credentials", path)
        carried["credentials"] = _credentials(given, folder, path)
    return carried


def _known(settings: dict[str, Any], part: str) -> dict[str, Any]:
    """The keys of one part that are carried as they are; logs the ones a room doesn't get."""
    carried = _CARRIED.get(part, ())
    prefix = f"sandbox.{part}." if part else "sandbox."
    left = settings.keys() - set(carried) - set(_CHANGED[part])
    log_left_behind(tuple(sorted(prefix + name for name in left)))
    return {name: value for name, value in settings.items() if name in carried}


def _network(value: Any, path: Path) -> dict[str, Any]:
    """The network part: hosts the owner allowed, everything else refused without a question."""
    given = json_object(value, "sandbox.network", path)
    network = _known(given, "network")
    if any(name in given for name in _PROXY_KEYS):
        # Their proxy may allow less than the list does, so without it a room gets no hosts.
        network |= {"allowedDomains": [], "allow": []}
    if "ask" in given:
        asked = json_list(given["ask"], "sandbox.network.ask", path)
        denied = json_list(given.get("deny", []), "sandbox.network.deny", path)
        network["deny"] = [*denied, *map(_as_deny, asked)]
    # Explicit, so that no list can't mean no limit.
    network.setdefault("allowedDomains", [])
    return {**network, "strictAllowlist": True}


def _filesystem(given: dict[str, Any], folder: Path, path: Path) -> dict[str, Any]:
    """The filesystem part, with absolute paths and nothing that asks."""
    files = {
        name: _absolute_entries(entries, f"sandbox.filesystem.{name}", folder, path)
        for name, entries in _known(given, "filesystem").items()
    }
    if "ask" in given:
        asked = _absolute_entries(given["ask"], "sandbox.filesystem.ask", folder, path)
        files["deny"] = [*files.get("deny", []), *map(_as_deny, asked)]
    return files


def _as_deny(entry: Any) -> Any:
    """An ask entry without what only concerns the question."""
    if not isinstance(entry, dict):
        return entry
    return {name: value for name, value in entry.items() if name not in _ASK_ONLY}


def _credentials(given: dict[str, Any], folder: Path, path: Path) -> dict[str, Any]:
    """The credentials part, with every protected file and variable denied.

    A "mask" entry lets a sandboxed command use the real credential through the CLI's proxy
    without seeing it. The owner meant that for their own commands, not for other people's.
    """
    kept = _known(given, "credentials")
    # "none" opens the owner's known credential stores; without it the CLI's default closes them.
    if given.get("preset", "none") != "none":
        kept["preset"] = given["preset"]
    if "files" in given:
        paths = _entry_keys(given["files"], "path", "sandbox.credentials.files", path)
        kept["files"] = [{"path": _absolute_path(item, folder), "mode": "deny"} for item in paths]
    if "envVars" in given:
        names = _entry_keys(given["envVars"], "name", "sandbox.credentials.envVars", path)
        kept["envVars"] = [{"name": item, "mode": "deny"} for item in names]
    return kept


def _entry_keys(entries: Any, key: str, name: str, path: Path) -> list[str]:
    """What each entry of a list protects; ValueError when the list or an entry is malformed."""
    listed = json_list(entries, name, path)
    found = [json_object(entry, f"an entry of {name}", path).get(key) for entry in listed]
    return strings(found, f"the {key}s of {name}", path)


def _absolute_entries(entries: Any, name: str, folder: Path, path: Path) -> list[Any]:
    """One list of paths made absolute: each entry a path, or {"path": one or several}."""
    absolute: list[Any] = []
    for entry in json_list(entries, name, path):
        if isinstance(entry, dict):
            given = entry.get("path")
            paths = strings(given if isinstance(given, list) else [given], name, path)
            absolute.append({**entry, "path": [_absolute_path(item, folder) for item in paths]})
        else:
            [item] = strings([entry], name, path)
            absolute.append(_absolute_path(item, folder))
    return absolute


def _absolute_path(item: str, folder: Path) -> str:
    """A sandbox path; one relative to the config folder ("logs", "./logs") made absolute."""
    if _ABSOLUTE_PATH.match(item):
        return item
    return f"{literal_folder(folder)}/{item.removeprefix('./')}"
