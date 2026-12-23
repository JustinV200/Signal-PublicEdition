"""Which snapshot to restore, what its manifest says, and which parts were asked for."""

import json
from dataclasses import dataclass

from signal_backup.engine import Restic, Snapshot
from signal_backup.errors import BackupError, RestoreRefused

_STAGING_END = "/tools/backup/.state/staging"


@dataclass(frozen=True)
class Chosen:
    """One snapshot and what goes with it.

    Attributes:
        staging: Its staging folder, as the snapshot names it.
        manifest: That folder's manifest.json.
        notes: Things to tell the user about the choice.
        rooms_moved: What the highest-numbered snapshot of the repo says.
    """

    snapshot: Snapshot
    staging: str
    manifest: dict
    notes: tuple[str, ...]
    rooms_moved: bool


def in_snapshot(native: str) -> str:
    """A path of the PC that made the snapshot (either system) as the snapshot names it."""
    path = native.replace("\\", "/")
    if path[1:2] == ":":
        path = "/" + path[0] + path[2:]
    return path.rstrip("/")


def choose(restic: Restic, wanted: str | None) -> Chosen:
    """The snapshot `wanted` (its id or the start of it), else the complete one with the highest
    number: never the latest date.

    Raises:
        BackupError: There's no such snapshot, or its manifest can't be read.
    """
    snapshots = restic.snapshots()  # lowest number first
    if not snapshots:
        raise BackupError("the backup holds no snapshot")
    notes: tuple[str, ...] = ()
    if wanted:
        found = [s for s in snapshots if s.id.startswith(wanted)]
        if len(found) != 1:
            raise BackupError(f"{len(found)} snapshots start with {wanted}; see `backup snapshots`")
        snapshot = found[0]
    else:
        complete = [s for s in snapshots if "nightly" in s.tags]
        if not complete:
            raise BackupError(
                "no backup is complete; pick one from `backup snapshots` with --snapshot"
            )
        snapshot = complete[-1]
        newer = [s for s in snapshots if s.seq > snapshot.seq and "partial" in s.tags]
        if newer:
            notes = (f"A newer backup with files left out exists: --snapshot {newer[-1].id[:8]}",)
    staging, manifest = _read_manifest(restic, snapshot)
    last = snapshots[-1]
    latest = manifest if last.id == snapshot.id else _read_manifest(restic, last)[1]
    return Chosen(snapshot, staging, manifest, notes, latest.get("rooms_moved") is True)


def _read_manifest(restic: Restic, snapshot: Snapshot) -> tuple[str, dict]:
    paths = (in_snapshot(path) for path in snapshot.paths)
    staging = next((p for p in paths if p.endswith(_STAGING_END)), None)
    if staging is None:
        raise BackupError("this snapshot has no staging folder, so it isn't one of ours")
    try:
        manifest = json.loads(restic.dump(snapshot.id, f"{staging}/manifest.json"))
    except ValueError as error:
        raise BackupError("the snapshot's manifest can't be read") from error
    if not isinstance(manifest, dict) or manifest.get("v") != 1:
        raise BackupError("the snapshot's manifest is of a version this tool doesn't know")
    return staging, manifest


def select_parts(manifest: dict, wanted: tuple[str, ...], in_place: bool) -> list[dict]:
    """The manifest's parts that were asked for (all by default).

    In place, git parts are never included.

    Raises:
        RestoreRefused: An unknown part, or a git part asked for in place.
    """
    parts = {part["id"]: part for part in manifest["parts"]}
    unknown = [part_id for part_id in wanted if part_id not in parts]
    if unknown:
        raise RestoreRefused(f"no part {unknown[0]}; there are: {', '.join(parts)}")
    ids = list(wanted or parts)
    if in_place:
        if any(parts[i]["kind"] == "git" for i in wanted):
            raise RestoreRefused("unpushed work is only restored to a folder, not in place")

        ids = [i for i in ids if parts[i]["kind"] != "git"]
    return [parts[part_id] for part_id in ids]
