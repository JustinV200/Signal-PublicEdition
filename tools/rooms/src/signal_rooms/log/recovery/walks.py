"""Graph walk for the spent-code rule (spent.py): each ancestor of the uses read once.

Part of log/recovery. Pure and iterative (no recursion, so a 5000-entry chain is fine).
"""

from collections.abc import Mapping
from typing import Any, Protocol


class EntryLike(Protocol):
    """What the rule reads of a graph entry."""

    @property
    def hash(self) -> str: ...

    @property
    def author(self) -> str: ...

    @property
    def body(self) -> Mapping[str, Any]: ...


class GraphView(Protocol):
    """What the rule reads of the log graph (U07's LogGraph satisfies this)."""

    @property
    def entries(self) -> Mapping[str, Any]: ...

    @property
    def root(self) -> str | None: ...


def _reachable_tree(graph: GraphView, uses: list[str]) -> dict[str, list[str]]:
    """parent -> child hashes over every ancestor of `uses`, each visited once.

    A use whose parent chain never reaches the root (an orphan) is left out.
    """
    tree: dict[str, list[str]] = {}
    seen: set[str] = set()
    for use in uses:
        path, node = [], use
        while node in graph.entries and node not in seen:
            path.append(node)
            parent = graph.entries[node].body.get("parent")
            if parent is None:
                break
            node = parent
        joins_seen = node in seen  # the walk met a known branch: link to it
        if not (joins_seen or (path and path[-1] == graph.root)):
            continue
        seen.update(path)
        for child, parent in zip(path, [*path[1:], node] if joins_seen else path[1:], strict=False):
            tree.setdefault(parent, []).append(child)
    return tree


def nested_uses(graph: GraphView, uses: list[str]) -> dict[str, str | None]:
    """For each use that reaches the root: the earliest other use among its strict ancestors.

    One depth-first pass over the uses' ancestors; uses that never reach the root (orphans)
    are left out of the result.
    """
    tree = _reachable_tree(graph, uses)
    wanted = set(uses)
    first: list[str] = []  # at most one: the earliest use on the current path
    above: dict[str, str | None] = {}
    todo: list[tuple[str, bool]] = [(graph.root, False)] if graph.root else []
    while todo:
        node, leaving = todo.pop()
        if leaving:
            if first and first[0] == node:
                first.clear()
            continue
        if node in wanted:
            above[node] = first[0] if first else None
            if not first:
                first.append(node)
        todo.append((node, True))
        todo.extend((child, False) for child in tree.get(node, ()))
    return above
