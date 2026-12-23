"""Folder import: a skill folder on this PC, read once and admitted (admit.py).

Make one with Claude imports its draft through here too.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from signal_console.skills.imports.limits import ImportRefused
from signal_console.skills.imports.snapshot import read_tree
from signal_console.skills.imports.sources.admit import ImportRequest, admit

if TYPE_CHECKING:
    from signal_console.skills.imports import ImportContext


async def import_folder(context: ImportContext, folder: Path, request: ImportRequest) -> dict:
    """Import a skill from a local folder into quarantine.

    Args:
        context: Where things live (skills/imports.ImportContext).
        folder: An absolute path to the skill's folder (SKILL.md at its top).
        request: The name and replace choices.

    Returns:
        The pending import's summary (see `admit`).

    Raises:
        ImportRefused: A network path, a link, a hardlink, the size cap, a bad or taken
            name, or no SKILL.md.
    """
    if not folder.is_absolute():
        raise ImportRefused("Give the folder's full path.")
    # A UNC or device path (\\host\share, \\?\...) would reach out over SMB with the
    # owner's Windows sign-in, to a host the path picked.
    if str(folder).startswith(("\\\\", "//")):
        raise ImportRefused("Network and device paths aren't allowed; copy the folder here first.")
    snapshot = await asyncio.to_thread(read_tree, folder)
    return await admit(context, snapshot, f"folder {folder}", folder.name, request)
