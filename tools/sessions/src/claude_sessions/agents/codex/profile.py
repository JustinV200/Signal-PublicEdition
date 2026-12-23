"""filesystem_rules: the permission profile's file table, from Claude's secret lists.

An allowed command, an escalated one too, can't read what is "none" here (measured on
codex 0.179.0). A plain path goes in only when it exists: one whose parent folder is
missing made every command fail. Globs are safe either way.
"""

from pathlib import Path

from claude_sessions.agents.claude.secret_rules import (
    ABSOLUTE_SECRET_PATHS,
    SECRET_DIRS,
    SECRET_HOME_PATHS,
    SECRET_NAME_PATTERNS,
    SECRET_PROJECT_DIRS,
)
from claude_sessions.config import REPO_ROOT
from claude_sessions.repos.worktrees import WORKTREES_DIR_NAME


def filesystem_rules(cwd: Path, home: Path, can_edit: bool, checkouts: tuple[Path, ...]) -> dict:
    """The `permissions.signal.filesystem` table of one agent.

    Args:
        cwd: The agent's folder, resolved.
        home: Signal's Codex home, which holds the sign-in file.
        can_edit: Whether the role may write in its folder.
        checkouts: Signal's own checkouts, whose tools keep tokens and profiles.
    """
    inside: dict[str, str] = {".": "write" if can_edit else "read"}
    inside |= {f"**/{name}": "none" for name in SECRET_NAME_PATTERNS}
    for folder in (*SECRET_DIRS, *SECRET_PROJECT_DIRS):
        inside |= {f"**/{folder}": "none", f"**/{folder}/**": "none"}
    rules: dict = {":root": "read", ":slash_tmp": "write", ":project_roots": inside}
    rules[str(home.resolve())] = "none"
    for checkout in checkouts:
        for folder in SECRET_DIRS:
            rules |= {
                f"{checkout}/tools/**/{folder}": "none",
                f"{checkout}/tools/**/{folder}/**": "none",
            }
    for base in _worktree_folders((cwd, *checkouts)):
        # A private job's worktree: no cloud model reads it (claude/secret_rules.py).
        folder = f"{base}/*/private-s-????????"
        rules |= {folder: "none", f"{folder}/**": "none"}
    for path in _plain_paths(cwd, checkouts):
        if path.exists():
            rules[str(path.resolve())] = "none"
    return rules


def _worktree_folders(paths: tuple[Path, ...]) -> tuple[Path, ...]:
    """The `.signal-worktrees` folder each path is in, or else the one beside it."""
    found = []
    for path in paths:
        parts = path.resolve().parts
        if WORKTREES_DIR_NAME in parts:
            found.append(Path(*parts[: parts.index(WORKTREES_DIR_NAME) + 1]))
        else:
            found.append(path.resolve().parent / WORKTREES_DIR_NAME)
    return tuple(dict.fromkeys(found))


def signal_checkouts(main: Path | None) -> tuple[Path, ...]:
    """This checkout, and the main one when this is a worktree."""
    return tuple(dict.fromkeys(path for path in (REPO_ROOT, main) if path is not None))


def _plain_paths(cwd: Path, checkouts: tuple[Path, ...]) -> list[Path]:
    user = Path.home()
    paths = [user / entry for entry in SECRET_HOME_PATHS]
    # "//x/y" is the rule spelling of the absolute path "/x/y".
    paths += [Path(entry[1:]) for entry in ABSOLUTE_SECRET_PATHS]
    for checkout in checkouts:
        paths.append(checkout / ".env")
        paths += [checkout / folder for folder in SECRET_PROJECT_DIRS]
    # A path that holds the agent's own folder would take the whole job away.
    return [path for path in paths if not cwd.is_relative_to(path.resolve())]
