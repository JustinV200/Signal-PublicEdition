"""Make the target's files match the local repo's, without trusting a damaged local file.

`mirror_up` only adds and repairs; `delete_extras` is the only place a good remote file goes,
and it takes a `mirror_up` that passed.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from signal_backup import engine
from signal_backup.engine import KINDS, RepoFile
from signal_backup.errors import (
    BackupError,
    LocalDamage,
    NotFinished,
    TargetError,
    TargetMismatch,
    WrongKey,
)
from signal_backup.target.base import RemoteFile, Target
from signal_backup.target.verify import check_files, config_differs

_BATCH_FILES = 50
_BATCH_BYTES = 1_000_000_000
# The order files are deleted in: nothing goes while a file that points at it is there.
_DELETE_ORDER = ("snapshots", "index", "data")
# Read back before anything is deleted: what restic needs to open the repo and use the data.
_PROOF_KINDS = ("keys", "index", "snapshots")
_DAMAGED = "the local backup is damaged; bring back the target's copy with `backup adopt`"

Listing = dict[str, dict[str, RemoteFile]]


@dataclass(frozen=True)
class MirrorReport:
    """A mirror that passed.

    `covered` is the local files it proved are on the target, `sent` the names it uploaded
    (drop them from the read-back record), `tmp` its folder for downloads.
    """

    uploaded: int
    bytes: int
    covered: frozenset[tuple[str, str]]
    sent: frozenset[str]
    tmp: Path


def _refuse_other_repo(local: dict[tuple[str, str], RepoFile], listed: Listing) -> None:
    """For a target whose `config` differs: is it another repo's, or ours with that file damaged?

    The other files are named by the hash of their encrypted contents, so sharing one name proves
    the same repo. A target with no other files counts as ours. That is safe when several PCs
    share a target, because each has its own `<pc_id>` folder and only that folder is read here.

    Raises:
        TargetMismatch: It has repo files and none of them is ours.
    """
    there = {(kind, name) for kind in KINDS[1:] for name in listed[kind]}
    if there and not there & local.keys():
        raise TargetMismatch("the target holds a different backup")


def _check_opens(opens_repo: Callable[[], object]) -> None:
    """Our `config` has no hash for a name, so restic is asked before it's sent anywhere."""
    try:
        opens_repo()
    except (WrongKey, NotFinished):
        raise  # neither says anything about the files
    except BackupError as error:
        raise LocalDamage(_DAMAGED) from error


def _batches(files: list[RepoFile]) -> Iterator[list[RepoFile]]:
    batch: list[RepoFile] = []
    size = 0
    for file in files:
        if batch and (len(batch) >= _BATCH_FILES or size + file.size > _BATCH_BYTES):
            yield batch
            batch, size = [], 0
        batch.append(file)
        size += file.size
    if batch:
        yield batch


def _missing(files: list[RepoFile], listed: dict[str, RemoteFile]) -> list[RepoFile]:
    """Those not on the target with the right size."""
    return [f for f in files if f.name not in listed or listed[f.name].size != f.size]


def _send_kind(
    target: Target, kind: str, send: list[RepoFile], listed: dict[str, RemoteFile]
) -> None:
    """Replace and add the files of one kind. A fresh listing, not the upload, says it worked."""
    wrong = [file.name for file in send if file.name in listed]
    # A target that overwrites is never left without the file.
    if wrong and not target.overwrites:
        target.remove(kind, wrong)
    for batch in _batches(send):
        try:
            target.upload(batch)
        except TargetError as error:
            lost = _missing(batch, target.list(kind))
            if lost:
                raise TargetError(f"{len(lost)} files didn't reach the target: {error}") from error


def mirror_up(
    repo: Path, target: Target, tmp: Path, opens_repo: Callable[[], object]
) -> MirrorReport:
    """Put every file of the local repo on the target, kind by kind, snapshots last.

    A damaged or missing `config` on our own target is replaced (see `_refuse_other_repo`).

    Args:
        repo: The local repo.
        target: Where the copy goes.
        tmp: A folder for downloads from the target.
        opens_repo: Raises BackupError if restic can't open the local repo; `Restic.snapshots`
            does. Called only when our `config` is about to be sent.

    Returns:
        The report `delete_extras` needs.

    Raises:
        TargetMismatch: The target holds another repo. Nothing changed.
        LocalDamage: A file that had to be sent is damaged. Nothing changed.
        WrongKey: The key doesn't open the local repo. Nothing changed.
        NotFinished: `opens_repo` met a lock or a time limit. Nothing changed.
        TargetError: A file isn't on the target with the right size, or `config` not as sent.
    """
    local = engine.scan_repo(repo)
    if ("config", "config") not in local:
        raise LocalDamage(_DAMAGED)
    config = local["config", "config"]
    listed = {kind: target.list(kind) for kind in KINDS}
    files = {kind: [f for f in local.values() if f.kind == kind] for kind in KINDS}
    send = {kind: _missing(files[kind], listed[kind]) for kind in KINDS}
    folder = tmp / "config-check"
    if "config" not in listed["config"] or config_differs(target, config, folder):
        _refuse_other_repo(local, listed)
        send["config"] = [config]
    # All checks come before anything on the target is touched.
    if not all(engine.is_intact(file) for kind in KINDS for file in send[kind]):
        raise LocalDamage(_DAMAGED)
    if send["config"]:
        _check_opens(opens_repo)
    for kind in KINDS:
        _send_kind(target, kind, send[kind], listed[kind])
        lost = _missing(files[kind], target.list(kind))
        if lost:
            raise TargetError(f"{len(lost)} files in {kind} aren't on the target after the upload")
        # The listing only shows the size of `config`, so it's read back too.
        if kind == "config" and send[kind] and config_differs(target, config, folder):
            raise TargetError("the target's config isn't what was sent")
    sent = [file for kind in KINDS for file in send[kind]]
    return MirrorReport(
        uploaded=len(sent),
        bytes=sum(file.size for file in sent),
        covered=frozenset(local),
        sent=frozenset(file.name for file in sent),
        tmp=tmp,
    )


def delete_extras(repo: Path, target: Target, report: MirrorReport, forgotten: set[str]) -> int:
    """Delete from the target what the local repo no longer has.

    Before the first delete, every key, index and snapshot file that stays is downloaded and
    checked: the listing only shows that the new ones have the right size.

    Args:
        repo: The local repo, unchanged since `report`.
        target: The target `report` was made on.
        report: From a `mirror_up` that passed in this process.
        forgotten: Snapshot ids our own retention named.

    Returns:
        How many files were deleted.

    Raises:
        TargetError: Nothing was deleted because the repo changed, the listing lacks files, a
            file that stays is damaged or the target has a snapshot we don't know; or a
            delete didn't happen.
        LocalDamage: A file is damaged here and on the target. Nothing was deleted.
    """
    files = engine.scan_repo(repo)
    local = frozenset(files)
    if local != report.covered:
        raise TargetError("the local backup changed since it was mirrored; nothing was deleted")
    listed = {kind: set(target.list(kind)) for kind in _DELETE_ORDER}
    ours = {kind: {name for k, name in local if k == kind} for kind in _DELETE_ORDER}
    if any(ours[kind] - listed[kind] for kind in _DELETE_ORDER):
        raise TargetError("the target's list is missing files; nothing was deleted")
    unknown = listed["snapshots"] - ours["snapshots"] - forgotten
    if unknown:
        raise TargetError(
            f"the target has {len(unknown)} snapshots this PC doesn't know; nothing was deleted"
        )
    if any(listed[kind] - ours[kind] for kind in _DELETE_ORDER):
        proof = [file for file in files.values() if file.kind in _PROOF_KINDS]
        check_files(target, proof, report.tmp / "proof")
    deleted = 0
    for kind in _DELETE_ORDER:
        extras = sorted(listed[kind] - ours[kind])
        if not extras:
            continue
        target.remove(kind, extras)
        # A snapshot that stayed still needs its index and data, so stop here.
        if set(target.list(kind)) & set(extras):
            raise TargetError(f"the target didn't delete every file in {kind}")
        deleted += len(extras)
    return deleted
