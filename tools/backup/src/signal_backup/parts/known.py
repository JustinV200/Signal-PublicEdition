"""The table of what gets backed up and what has to be typed in again."""

import os
import sys
from pathlib import Path

from signal_backup.config import Settings, check_target_apart
from signal_backup.parts.excludes import part_patterns
from signal_backup.parts.model import Part, Reenter
from signal_backup.parts.repos import find_repos
from signal_backup.paths import BackupPaths

# Losing either means there's nothing worth calling a backup.
REQUIRED = ("signal", "claude")
_SECRET = {"signal", "claude", "claude-json", "vault", "signal-keys"}
REENTER = (
    Reenter("mail", "sign in to each account again"),
    Reenter("calendar", "sign in again"),
    Reenter("rcs", "pair the phone again"),
    Reenter("vault", "type the logins again"),
    Reenter("browser", "sign in to the sites again"),
    Reenter("jobhunt", "sign in to the job site accounts again"),
    Reenter("rooms", "on another PC: recovery code, or be added again"),
    Reenter("Claude Code", "log in again"),
    Reenter("Proton Drive", "sign in again (backup target sign-in)"),
)


def find_parts(paths: BackupPaths, settings: Settings) -> list[Part]:
    """Every part, there or not; repos are the ones found now.

    Raises:
        BackupError: The folder target overlaps a backed-up folder.
    """
    fixed = [
        ("signal", "tree", paths.repo_root),
        ("claude", "tree", paths.home / ".claude"),
        ("claude-json", "file", paths.home / ".claude.json"),
        ("rooms-folders", "tree", paths.home / "Signal Rooms"),
        ("vault", "tree", paths.local_data / "signal-vault"),
    ]
    if sys.platform != "win32":
        fixed.append(("signal-keys", "tree", paths.home / ".local" / "share" / "signal"))
    for number, path in enumerate(settings.extra_paths, 1):
        fixed.append((f"extra:{number}", "file" if os.path.isfile(path) else "tree", path))
    parts = [_part(part_id, kind, path) for part_id, kind, path in fixed]
    parts += _git_parts(settings, paths.repo_root)
    check_target_apart(settings, (part.path for part in parts))
    return parts


def _part(part_id: str, kind: str, path: Path) -> Part:
    patterns = part_patterns(part_id, path)
    exclude = tuple(Path(pattern) for pattern in patterns if not pattern.startswith("!"))
    # os.path's test is False, not an error, for a loop or a folder we may not look into.
    return Part(part_id, kind, path, os.path.exists(path), exclude, part_id in _SECRET)


def _git_parts(settings: Settings, own: Path) -> list[Part]:
    parts: list[Part] = []
    taken: set[str] = set()
    for repo in find_repos(settings.repo_roots, own):
        name, number = repo.name or "root", 1
        while name.casefold() in taken:
            number += 1
            name = f"{repo.name}-{number}"
        taken.add(name.casefold())
        parts.append(Part(f"git:{name}", "git", repo, True))
    return parts
