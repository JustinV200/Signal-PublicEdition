"""manifest.json: what the snapshot holds and which PC made it. Written last, and kept aside once
its snapshot is on the target.
"""

import json
import platform
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from signal_jsonstate import StateFileError, write_text_atomic

from signal_backup.engine import snapshot_path
from signal_backup.errors import BackupError
from signal_backup.parts import Part, pc_id
from signal_backup.paths import BackupPaths


def mark_delivered(paths: BackupPaths) -> None:
    """Call once the snapshot staging/ was built for is on the target: later runs name what
    that backup had and this PC has lost. Does nothing without a manifest.

    Raises:
        BackupError: It couldn't be copied.
    """
    try:
        text = paths.staging.joinpath("manifest.json").read_text(encoding="utf-8")
        write_text_atomic(paths.delivered_file, text)
    except FileNotFoundError:
        return
    except (OSError, StateFileError) as error:
        raise BackupError(f"couldn't record what reached the target: {error}") from error


def write_manifest(
    paths: BackupPaths,
    parts: list[Part],
    databases: list[tuple[str, Path]],
    now: datetime,
    linked: dict[str, Path],
) -> None:
    """Write staging/manifest.json.

    Args:
        parts: All parts; only the existing ones are listed.
        databases: (part id, path within the part) of each staged copy.
        linked: Where each part that is reached through a link really is, by part id. Its
            files are under that path in the snapshot.
        now: When the snapshot is made, with an offset.

    Raises:
        BackupError: No machine id.
        OSError: It couldn't be written.
    """
    manifest = {
        "v": 1,
        "made_at": now.isoformat(),
        "platform": sys.platform,
        "pc_id": pc_id(paths.home),
        "host": platform.node(),
        "tool_version": version("signal-backup"),
        "parts": [
            {
                "id": part.id,
                "kind": part.kind,
                "path": str(part.path),
                "resolved_path": str(linked.get(part.id, part.path)),
                "snapshot_path": snapshot_path(linked.get(part.id, part.path)),
            }
            for part in parts
            if part.exists
        ],
        "databases": [{"part": part_id, "rel": rel.as_posix()} for part_id, rel in databases],
        "rooms_moved": (
            paths.repo_root / "tools" / "rooms" / ".state" / "identity.moved.json"
        ).exists(),
    }
    paths.staging.joinpath("manifest.json").write_text(json.dumps(manifest, indent=1), "utf-8")
