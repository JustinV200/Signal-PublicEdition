"""A fake sessions-daemon client for command tests: canned commands and tree, records ops."""

from pathlib import Path
from typing import Any

from signal_console.skills.catalog import SkillSource

AGENT = "s-1a2b3c4d"
ROWS = [
    {
        "name": "clear",
        "description": "Fresh start",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": ["reset"],
    },
    {
        "name": "compact",
        "description": "Summarise",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": [],
    },
    {
        "name": "stop",
        "description": "Stop the turn",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": [],
    },
    {
        "name": "model",
        "description": "Switch model",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": [],
    },
    {
        "name": "context",
        "description": "Context use",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": [],
    },
    {
        "name": "cost",
        "description": "Cost",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": ["usage"],
    },
    {
        "name": "help",
        "description": "List commands",
        "kind": "session",
        "supported": True,
        "reason": "",
        "aliases": [],
    },
    {
        "name": "review",
        "description": "Review code",
        "kind": "prompt",
        "supported": True,
        "reason": "",
        "aliases": [],
    },
    {
        "name": "vim",
        "description": "Vim mode",
        "kind": "prompt",
        "supported": False,
        "reason": "Terminal only.",
        "aliases": [],
    },
]
TREE = {
    "main": {"id": AGENT, "name": "main", "ctx_pct": 42, "compaction_count": 1, "cost_usd": 1.5},
    "managers": [],
}


class FakeDaemonClient:
    """Stands in for DaemonClient: canned commands and tree, records the ops it is asked to run."""

    def __init__(self, extra_rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = [*ROWS, *(extra_rows or [])]
        self.ops: list[tuple[str, dict[str, Any]]] = []

    async def commands(self, agent: str) -> dict[str, Any]:
        return {"agent": agent, "commands": self.rows}

    async def set_model(self, agent: str, model: str) -> None:
        self.ops.append(("set_model", {"agent": agent, "model": model}))

    async def call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        if op == "tree":
            return TREE
        self.ops.append((op, args or {}))


def make_skill(root: Path, name: str, body: str) -> SkillSource:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {body}\n---\n")
    return SkillSource(root.name, root)
