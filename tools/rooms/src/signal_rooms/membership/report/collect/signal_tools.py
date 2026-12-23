"""Which Signal tools are active, and the names of this user's skills and MCP servers.

Part of membership/report/collect. Only names are read: MCP entries hold commands and may hold
secrets, so their values are never touched.
"""

import json
import logging
from pathlib import Path

from signal_rooms.membership.report.collect.run import run_json, tool_command
from signal_rooms.paths import REPO_ROOT

log = logging.getLogger(__name__)
_STATUS_TIMEOUT_S = 60.0  # setup checks every tool; about 10 s here


def active_tools() -> list[dict[str, str]]:
    """`[{"id", "name"}]` of the tools setup says are active and not switched off."""
    rows = run_json(tool_command("setup", "status", "--json"), _STATUS_TIMEOUT_S)
    if not isinstance(rows, list):
        return []
    return [
        {"id": row.get("id"), "name": row.get("name")}
        for row in rows
        if isinstance(row, dict) and row.get("state") == "active" and row.get("active") is not False
    ]


def skill_names() -> list[str]:
    """Folder names holding a SKILL.md, from the user's and this repo's skills."""
    names: set[str] = set()
    for root in (Path.home() / ".claude" / "skills", REPO_ROOT / ".claude" / "skills"):
        try:
            names.update(p.name for p in root.iterdir() if (p / "SKILL.md").is_file())
        except OSError:
            continue  # no skills folder
    return sorted(names)


def mcp_server_names() -> list[str]:
    """The `mcpServers` names in this repo's .mcp.json and the user's ~/.claude.json."""
    names: set[str] = set()
    for path in (REPO_ROOT / ".mcp.json", Path.home() / ".claude.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            log.debug("report: can't read %s", path.name)
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if isinstance(servers, dict):
            names.update(servers)
    return sorted(names)
