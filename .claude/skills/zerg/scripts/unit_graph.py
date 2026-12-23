"""The zerg unit graph: validates `graph.json` and orders the units into waves.

Checks ids, kinds, models, sizes, safe owned paths, disjoint ownership and dependencies with
no cycles. Pure; no I/O. Used by zerg.py `check`, `preflight` and `collect`.
"""

import re
from typing import Any, NamedTuple

KINDS = ("code", "in_place", "integration")
PLANNER_MODELS = ("sonnet", "haiku")
SIZES = ("s", "m", "l")
ID_PATTERN = re.compile(r"[a-z0-9-]{1,32}")  # used with fullmatch
WILDCARD_CHARS = "*?["
DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


class GraphCheck(NamedTuple):
    """The result of check_graph.

    Attributes:
        problems: one plain sentence per problem; empty when the graph is valid.
        units: the units in input order, with owns normalised (only when valid, else []).
        waves: unit ids per wave, the integration unit alone last (only when valid, else []).
    """

    problems: list[str]
    units: list[dict[str, Any]]
    waves: list[list[str]]


def normalise_owned_path(text: object) -> str | None:
    """A safe repo-relative `/` path (a trailing `/` kept), or None when it isn't one."""
    if not isinstance(text, str) or not text.strip():
        return None
    path = text.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    if path.startswith("/") or DRIVE_PATTERN.match(path):
        return None
    if any(char in path for char in WILDCARD_CHARS):
        return None
    segments = path.split("/")
    if segments[-1] == "":
        segments = segments[:-1]
    if not segments or any(seg in ("", ".", "..") for seg in segments):
        return None
    return path


def is_owned(path: str, owns: list[str]) -> bool:
    """True when the repo-relative `path` is an owned file or sits under an owned folder."""
    low = path.casefold()
    for owned in owns:
        item = owned.casefold()
        if low == item or (item.endswith("/") and low.startswith(item)):
            return True
    return False


def _unit_problems(unit: object, index: int) -> tuple[list[str], dict[str, Any]]:
    """Problems with one unit plus a copy of it with owns normalised."""
    if not isinstance(unit, dict):
        return [f"unit {index + 1} isn't an object"], {}
    copy = dict(unit)
    uid = unit.get("id")
    name = uid if isinstance(uid, str) and ID_PATTERN.fullmatch(uid) else f"unit {index + 1}"
    problems = [] if name == uid else [f"{name} has a bad id (1-32 of a-z, 0-9, -)"]
    title = unit.get("title")
    if not isinstance(title, str) or not title.strip():
        problems.append(f"{name} needs a title")
    for key, allowed in (("kind", KINDS), ("model", PLANNER_MODELS), ("size", SIZES)):
        if unit.get(key) not in allowed:
            problems.append(f"{name}: {key} must be one of {', '.join(allowed)}")
    owns_problems, copy["owns"] = _owns(unit.get("owns"), name)
    problems += owns_problems + _list_problems(unit, name)
    if unit.get("model") == "haiku" and copy["owns"]:
        problems.append(f"{name} runs on haiku, which is only for units that own no files")
    return problems, copy


def _owns(raw: object, name: str) -> tuple[list[str], list[str]]:
    """(problems, normalised owns) for a unit's `owns` value."""
    if not isinstance(raw, list):
        return [f"{name}: owns must be a list"], []
    problems, owned = [], []
    for entry in raw:
        path = normalise_owned_path(entry)
        if path is None:
            problems.append(f"{name} owns an unsafe path: {entry!r}")
        else:
            owned.append(path)
    return problems, owned


def _list_problems(unit: dict[str, Any], name: str) -> list[str]:
    """Problems with the string lists `depends_on`, `acceptance` and `verify`."""
    problems = []
    for key, required in (("depends_on", False), ("acceptance", True), ("verify", False)):
        value = unit.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            problems.append(f"{name}: {key} must be a list of text")
        elif required and not value:
            problems.append(f"{name}: {key} can't be empty")
    return problems


def _overlap_problems(units: list[dict[str, Any]]) -> list[str]:
    """One problem per unit pair that owns the same path or a folder and something in it."""
    problems = []
    for i, first in enumerate(units):
        for second in units[i + 1 :]:
            longer = _first_overlap(first["owns"], second["owns"])
            if longer:
                problems.append(f"{first['id']} and {second['id']} both own {longer}")
    return problems


def _first_overlap(a_paths: list[str], b_paths: list[str]) -> str | None:
    """The longer of the first two overlapping paths, or None."""
    for a in a_paths:
        for b in b_paths:
            x, y = a.casefold(), b.casefold()
            nested = (x.endswith("/") and y.startswith(x)) or (y.endswith("/") and x.startswith(y))
            if x == y or nested:
                return max(a, b, key=len)
    return None


def _dependency_problems(units: list[dict[str, Any]]) -> list[str]:
    """Duplicate ids, the integration-unit count and bad `depends_on` entries."""
    ids = [u["id"] for u in units]
    problems = [f"{i} is used twice" for i in sorted(set(ids)) if ids.count(i) > 1]
    integration = [u["id"] for u in units if u["kind"] == "integration"]
    if len(integration) != 1:
        problems.append(f"need exactly one integration unit, found {len(integration)}")
    for unit in units:
        for dep in unit.get("depends_on", []):
            if dep not in ids:
                problems.append(f"{unit['id']} depends on unknown unit {dep}")
            elif dep == unit["id"]:
                problems.append(f"{unit['id']} depends on itself")
            elif dep in integration:
                problems.append(f"{unit['id']} depends on the integration unit")
    return problems


def _waves(units: list[dict[str, Any]]) -> tuple[list[str], list[list[str]]]:
    """(problems, waves): layers over the non-integration units, integration alone last."""
    rest = [u for u in units if u["kind"] != "integration"]
    placed: set[str] = set()
    waves: list[list[str]] = []
    while rest:
        layer = [u["id"] for u in rest if set(u.get("depends_on", [])) <= placed]
        if not layer:
            return [f"dependency cycle among: {', '.join(u['id'] for u in rest)}"], []
        waves.append(layer)
        placed.update(layer)
        rest = [u for u in rest if u["id"] not in placed]
    last = next(u["id"] for u in units if u["kind"] == "integration")
    return [], [*waves, [last]]


def check_graph(raw: object) -> GraphCheck:
    """Validate a parsed graph.json; on success return the normalised units and the waves."""
    items = raw.get("units") if isinstance(raw, dict) else None
    if not isinstance(items, list) or not items:
        return GraphCheck(["graph.json needs a non-empty list called units"], [], [])
    problems: list[str] = []
    units: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        found, copy = _unit_problems(item, index)
        problems += found
        units.append(copy)
    if not problems:
        problems = _dependency_problems(units) + _overlap_problems(units)
    waves: list[list[str]] = []
    if not problems:
        problems, waves = _waves(units)
    if problems:
        return GraphCheck(problems, [], [])
    return GraphCheck([], units, waves)
