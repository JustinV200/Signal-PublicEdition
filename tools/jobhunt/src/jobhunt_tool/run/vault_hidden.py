"""The vault's folder, which a job run must not be able to read (the service hides it)."""

import os
from collections.abc import Mapping
from pathlib import Path


def vault_folders(environ: Mapping[str, str], home: Path) -> list[Path]:
    """Where the vault keeps its data: the default place, and $XDG_DATA_HOME's when set."""
    folders = [home / ".local" / "share" / "signal-vault"]
    data_home = environ.get("XDG_DATA_HOME", "")
    if data_home and Path(data_home).is_absolute():
        moved = Path(data_home) / "signal-vault"
        if moved not in folders:
            folders.append(moved)
    return folders


def readable_vault(folders: list[Path]) -> Path | None:
    """The first folder that isn't hidden or absent, else None."""
    for folder in folders:
        try:
            with os.scandir(folder) as entries:
                next(entries, None)
        except (PermissionError, FileNotFoundError):
            continue
        except OSError:
            pass  # anything else doesn't prove it's hidden
        return folder
    return None
