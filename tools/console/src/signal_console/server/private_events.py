"""PrivateAgents: which events belong to a private agent (tools/sessions private mode).

The console shows a private agent on the PC, but writes nothing about it to its own files and
shows nothing of it on the phone. So every event of one is flagged `private` here, in one
place, whoever published it (the daemon's stream, or the owner's own typed message).
"""

from typing import Any


def without_private(tree: Any) -> Any:
    """The tree with no private agent in it."""
    if not isinstance(tree, dict) or not isinstance(tree.get("managers"), list):
        return tree
    managers = [node for node in tree["managers"] if not _is_private_node(node)]
    return {**tree, "managers": managers}


class PrivateAgents:
    """Learns which agents are private from the trees and events that pass."""

    def __init__(self) -> None:
        """Know of none yet."""
        self._ids: set[str] = set()

    def flag(self, name: str, data: dict[str, Any]) -> dict[str, Any]:
        """`data`, with `private: True` when it is a private agent's event."""
        if name == "tree":
            tree = data.get("tree")
            managers = tree.get("managers") if isinstance(tree, dict) else None
            nodes = managers if isinstance(managers, list) else []
            self._ids.update(str(node.get("id")) for node in nodes if _is_private_node(node))
            return data
        agent = data.get("agent")
        if data.get("private") is True:
            if isinstance(agent, str):
                self._ids.add(agent)
            return data
        is_private = isinstance(agent, str) and agent in self._ids
        return {**data, "private": True} if is_private else data


def _is_private_node(node: Any) -> bool:
    return isinstance(node, dict) and node.get("is_private") is True
