"""What the setup registry (`tools.json`) says about each tool, read as a data file.

No setup command prints a tool's MCP server names or hook events, so the page frame reads
`tools/setup/src/signal_setup/data/tools.json` directly. It is data, not an import, so the
tools stay standalone.
"""

import functools
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_console.paths import REPO_ROOT

TOOLS_JSON = REPO_ROOT / "tools" / "setup" / "src" / "signal_setup" / "data" / "tools.json"


@dataclass(frozen=True)
class ToolFacts:
    """One tool's registry entry, trimmed to what a page shows.

    Attributes:
        mcp: The MCP server names it adds to Claude Code.
        hooks: The Claude Code hook events it adds.
        needs: The tools that must be set up first.
        name: The tool's display name.
        schedules: Whether it offers the tool schedules contract (`<tool> schedules`).
        description: The one-line description the tools list shows.
        skills: The skills it installs into ~/.claude/skills/ (setup's tool skills).
    """

    mcp: tuple[str, ...]
    hooks: tuple[str, ...]
    needs: tuple[str, ...]
    name: str = ""
    schedules: bool = False
    description: str = ""
    skills: tuple[str, ...] = ()


@functools.cache
def load_registry(path: Path = TOOLS_JSON) -> dict[str, ToolFacts]:
    """The registry's tools by id (read once per path).

    Raises:
        OSError: The file can't be read.
        ValueError: It isn't the expected JSON (a missing key is a KeyError, also raised).
    """
    tools = json.loads(path.read_text(encoding="utf-8"))["tools"]
    return {entry["id"]: _facts(entry) for entry in tools}


def servers_to_tools(registry: dict[str, ToolFacts]) -> dict[str, list[str]]:
    """Each MCP server name mapped to the tools that add it."""
    owners: dict[str, list[str]] = {}
    for tool, facts in registry.items():
        for server in facts.mcp:
            owners.setdefault(server, []).append(tool)
    return owners


def skill_owners(registry: dict[str, ToolFacts]) -> dict[str, str]:
    """Each tool skill's name mapped to the display name of the tool that installs it."""
    return {skill: facts.name for facts in registry.values() for skill in facts.skills}


def _facts(entry: dict[str, Any]) -> ToolFacts:
    """A registry entry's facts; an MCP server is a name or a `{name, ...}` object."""
    servers = [s["name"] if isinstance(s, dict) else s for s in entry.get("mcp") or []]
    hooks = [hook["event"] for hook in entry.get("hooks") or []]
    needs = tuple(entry.get("needs") or [])
    return ToolFacts(
        tuple(servers),
        tuple(hooks),
        needs,
        entry.get("name", entry["id"]),
        bool(entry.get("schedules")),
        entry.get("description", ""),
        tuple(entry.get("skills") or []),
    )
