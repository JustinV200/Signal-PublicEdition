"""What should be there and isn't: parts that can't be reached, configured folders that are
missing, and parts the last backup on the target had.
"""

import json
import os
from pathlib import Path

from signal_backup.config import Settings
from signal_backup.parts.model import Part


def unreachable_parts(parts: list[Part]) -> list[str]:
    """Problems for parts that are there in name only: a link that loops or leads nowhere, or
    a path that may not be looked at.
    """
    words = []
    for part in parts:
        if part.exists:
            continue
        try:
            os.stat(part.path)
        except FileNotFoundError:
            if os.path.islink(part.path) or os.path.isjunction(part.path):
                words.append(f"{part.id} is a link that leads nowhere: {part.path}")
        except OSError as error:
            words.append(f"{part.id} can't be read ({error.strerror}): {part.path}")
    return words


def missing_configured(parts: list[Part], settings: Settings) -> list[str]:
    """Warnings for folders backup.toml names that aren't there."""
    words = [
        f"{part.path} is in extra_paths and isn't there"
        for part in parts
        if part.id.startswith("extra:") and not part.exists
    ]
    for root in settings.repo_roots:
        try:
            with os.scandir(root):
                pass
        except OSError:
            words.append(f"{root} is in repo_roots and isn't there, or can't be read")
    return words


def gone_parts(parts: list[Part], delivered: Path) -> list[str]:
    """Warnings for parts the last backup on the target had that are missing now.

    Extra paths aren't compared: their ids move when the list is edited, and
    `missing_configured` names them.

    Args:
        parts: The current ones.
        delivered: That backup's manifest.json; no warnings if it's missing or broken.
    """
    try:
        last = json.loads(delivered.read_text(encoding="utf-8"))["parts"]
        had = [str(entry["id"]) for entry in last]
    except (OSError, ValueError, KeyError, TypeError):
        return []  # no delivered backup to compare with
    there = {part.id for part in parts if part.exists}
    return [
        f"{part_id} was in the last backup and is gone"
        for part_id in had
        if part_id not in there and not part_id.startswith("extra:")
    ]
