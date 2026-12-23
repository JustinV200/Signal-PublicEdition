"""mcp_servers: which MCP servers a session gets when Signal picks them: worktree, room and
local sessions.

The repo's .mcp.json uses paths relative to the session's cwd (`--project tools/x`,
`--env-file .env`). A linked worktree has no `.env` and no tool venvs (both gitignored),
so every server would fail to start there. Instead the session gets the main checkout's
.mcp.json servers, each `uv run` pinned to the main checkout with `--directory`. The
Claude adapter passes them in its options (claude/options.py).

A room session gets the servers its policy picks, from the same file (room_mcp_servers).
A local session gets a few of Signal's own (signal_mcp_servers), never the folder's: a
repo's .mcp.json names commands that would run unasked.
Servers run outside the owner's shell sandbox, by the CLI's design, as they do in the
owner's own sessions.
"""

import json
import logging
import shutil
from pathlib import Path
from typing import Any

from claude_sessions.config import REPO_ROOT
from claude_sessions.roles import FULL_TRUST, ROOM_ALWAYS_REFUSED, SECURE, RoomPolicy

logger = logging.getLogger(__name__)

MCP_FILE_NAME = ".mcp.json"
GIT_FILE_PREFIX = "gitdir:"
WORKTREES_PARTS = (".git", "worktrees")


def main_checkout_for(cwd: Path) -> Path | None:
    """The main checkout when cwd is inside a linked git worktree, else None.

    Walks cwd and its parents to the first `.git`. A `.git` folder means a normal
    checkout (None). A `.git` file reading `gitdir: <main>/.git/worktrees/<name>`
    gives <main>, if `<main>/.git` is a folder. Anything else (unreadable, other
    layout) is None.
    """
    for folder in (cwd, *cwd.parents):
        git = folder / ".git"
        if git.is_dir():
            return None
        if git.is_file():
            return _main_from_git_file(git)
    return None


def _main_from_git_file(git_file: Path) -> Path | None:
    """The main checkout named by a worktree's `.git` file, or None for any other layout."""
    try:
        text = git_file.read_text(encoding="utf-8").strip()
        if not text.startswith(GIT_FILE_PREFIX):
            return None
        # The path may be relative to the folder holding the .git file.
        gitdir = (git_file.parent / text[len(GIT_FILE_PREFIX) :].strip()).resolve()
        if gitdir.parts[-3:-1] != WORKTREES_PARTS:
            return None
        main = gitdir.parents[2]
        return main if (main / ".git").is_dir() else None
    except (OSError, ValueError):  # unreadable, not UTF-8, or a NUL in the path
        return None


def worktree_mcp_servers(cwd: Path) -> dict[str, dict[str, Any]] | None:
    """The main checkout's .mcp.json servers, pinned to run there, when cwd is in a worktree.

    Returns None when cwd isn't in a worktree, or the main checkout's .mcp.json is
    missing, unreadable, not JSON, or has no "mcpServers" object (a warning is logged;
    the session then starts with the CLI's normal config).
    """
    main = main_checkout_for(cwd)
    if main is None:
        return None
    servers = _read_servers(main)
    if servers is None:
        return None
    return {name: _pinned(config, main) for name, config in servers.items()}


def room_mcp_servers(
    policy: RoomPolicy | None, checkout: Path = REPO_ROOT
) -> dict[str, dict[str, Any]]:
    """The servers a room session gets: the picked ones (full auto: all), from this Signal
    checkout's main copy and never from the run's folder.

    Args:
        policy: The session's limits; None or a mode without MCP tools gives none.
        checkout: This checkout (tests pass another).

    Returns:
        Server configs, without the always-refused servers. Empty when .mcp.json can't be
        read (with a warning). Only `uv run` servers are offered: any other command or
        relative path would be looked up in the run's folder, which other members write.
    """
    if policy is None or policy.mode not in (SECURE, FULL_TRUST):
        return {}
    picked = {pick.split("__")[1] for pick in policy.picks if pick.startswith("mcp__")}
    if not (policy.full_auto or picked):
        return {}
    main = main_checkout_for(checkout) or checkout
    uv = shutil.which("uv")
    servers = {}
    for name, config in (_read_servers(main) or {}).items():
        is_wanted = policy.full_auto or name in picked
        if not is_wanted or f"mcp__{name}" in ROOM_ALWAYS_REFUSED:
            continue
        if uv is None or not Path(uv).is_absolute() or not _is_uv_run(config):
            logger.warning("room session: MCP server %s isn't a `uv run` one; left out", name)
            continue
        servers[name] = {**_pinned(config, main), "command": uv}
    return servers


def signal_mcp_servers(
    names: tuple[str, ...], checkout: Path = REPO_ROOT
) -> dict[str, dict[str, Any]]:
    """The named `uv run` servers of this Signal checkout's main copy, pinned to it.

    Args:
        names: The servers wanted; one the file doesn't have is left out.
        checkout: This checkout (tests pass another).

    Returns:
        Server configs. Empty when .mcp.json can't be read or uv isn't found.
    """
    main = main_checkout_for(checkout) or checkout
    uv = shutil.which("uv")
    if uv is None or not Path(uv).is_absolute():
        logger.warning("uv isn't on PATH; no MCP servers for this session")
        return {}
    servers = _read_servers(main) or {}
    return {
        name: {**_pinned(servers[name], main), "command": uv}
        for name in names
        if name in servers and _is_uv_run(servers[name])
    }


def room_server_names(checkout: Path = REPO_ROOT) -> list[str]:
    """The servers a room's members can pick from, by name."""
    main = main_checkout_for(checkout) or checkout
    return sorted(
        name
        for name, config in (_read_servers(main) or {}).items()
        if f"mcp__{name}" not in ROOM_ALWAYS_REFUSED and _is_uv_run(config)
    )


def _read_servers(main_checkout: Path) -> dict[str, Any] | None:
    """The checkout's .mcp.json servers, or None with a warning when they can't be read."""
    try:
        text = (main_checkout / MCP_FILE_NAME).read_text(encoding="utf-8")
        servers = json.loads(text)["mcpServers"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("can't read %s in %s: %r", MCP_FILE_NAME, main_checkout, error)
        return None
    if not isinstance(servers, dict):
        logger.warning("%s in %s has no mcpServers object", MCP_FILE_NAME, main_checkout)
        return None
    return servers


def _is_uv_run(config: Any) -> bool:
    """Whether the server is a `uv run` command, which _pinned can tie to a checkout."""
    if not isinstance(config, dict) or config.get("command") != "uv":
        return False
    args = config.get("args")
    return isinstance(args, list) and args[:1] == ["run"]


def _pinned(config: dict[str, Any], main_checkout: Path) -> dict[str, Any]:
    """A copy of one server config whose `uv run` runs in main_checkout.

    Inserts `--directory <main>` right after `run` for a `uv run` command that lacks it.
    Other servers are returned unchanged (shortcut: a non-uv server with relative paths
    still resolves in the worktree; upgrade if one is ever added).
    """
    args = config.get("command") == "uv" and config.get("args")
    if not isinstance(args, list) or args[:1] != ["run"]:
        return config
    # Only uv's own options count: anything after `--` belongs to the wrapped command.
    uv_args = args[: args.index("--")] if "--" in args else args
    if "--directory" in uv_args:
        return config
    return {**config, "args": ["run", "--directory", str(main_checkout), *args[1:]]}
