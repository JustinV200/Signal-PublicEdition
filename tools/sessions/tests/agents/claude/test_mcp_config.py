"""Tests for mcp_config: worktree sessions run the main checkout's MCP servers."""

import json
from pathlib import Path

import pytest

from claude_sessions.agents.mcp_servers import worktree_mcp_servers

UV_SERVER = {"command": "uv", "args": ["run", "--project", "packages/mcpshim", "mcpshim"]}
NODE_SERVER = {"command": "node", "args": ["x.js"]}


def make_main(tmp_path: Path, mcp_text: str | None) -> Path:
    """A main checkout with a .git folder and, if given, a .mcp.json."""
    main = tmp_path / "main"
    (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
    if mcp_text is not None:
        (main / ".mcp.json").write_text(mcp_text, encoding="utf-8")
    return main


def make_worktree(tmp_path: Path, main: Path) -> Path:
    """A linked worktree folder whose .git file points into main."""
    wt = tmp_path / "wt"
    (wt / "tools").mkdir(parents=True)
    gitdir = main / ".git" / "worktrees" / "wt"
    (wt / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    return wt


def test_worktree_servers_run_from_the_main_checkout(tmp_path: Path) -> None:
    main = make_main(tmp_path, json.dumps({"mcpServers": {"a": UV_SERVER, "b": NODE_SERVER}}))
    wt = make_worktree(tmp_path, main)

    result = worktree_mcp_servers(wt / "tools")

    assert result is not None
    expected = ["run", "--directory", str(main.resolve()), *UV_SERVER["args"][1:]]
    assert result["a"]["args"] == expected
    assert result["b"] == NODE_SERVER


@pytest.mark.parametrize("mcp_text", [None, "not json", json.dumps({"mcpServers": []})])
def test_bad_main_config_gives_none(tmp_path: Path, mcp_text: str | None) -> None:
    wt = make_worktree(tmp_path, make_main(tmp_path, mcp_text))

    assert worktree_mcp_servers(wt) is None
