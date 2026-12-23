"""The commands the console answers from the tree and the command list: /context, /cost, /help."""

from typing import Any


def find_node(tree: dict[str, Any], agent: str) -> dict[str, Any] | None:
    """The tree node (main's or a manager's) with this id, or None."""
    nodes = [tree.get("main"), *(tree.get("managers") or [])]
    return next((node for node in nodes if node and node.get("id") == agent), None)


def context_text(node: dict[str, Any]) -> str:
    """How full the agent's context is, in words."""
    pct = node.get("ctx_pct")
    used = "isn't known yet" if pct is None else f"is {pct}% full"
    compactions = node.get("compaction_count") or 0
    return f"{node['name']}'s context {used} ({compactions} compactions so far)."


def cost_text(node: dict[str, Any]) -> str:
    """What the agent's session has cost, in words."""
    return f"{node['name']}'s session has cost ${float(node.get('cost_usd') or 0):.2f}."


def help_text(rows: list[dict[str, Any]]) -> str:
    """One line per command the agent can run: `/name: description`."""
    lines = [f"/{row['name']}: {row['description']}" for row in rows if row["supported"]]
    return "\n".join(lines) or "No commands are available."
