"""Sender side: make a one-commit bundle of a snapshot ref, and serve it in chunks.

Part of code/bundle/repo. The bundle holds one ref (git needs a ref to make a bundle) and a
single prerequisite, the commit's parent. Files live in the room's `wip_out` folder under the
name `bundle_name` gives, so a chunk ask is answered only from there.
"""

import hashlib
from pathlib import Path

from signal_rooms.code.bundle.model import MAX_BUNDLE_BYTES, BundleError, Offer
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.owner_only import replace_file

BUNDLE_TIMEOUT_S = 120
_HASH_BLOCK = 1024 * 1024


def bundle_name(repo_id: str, commit: str) -> str:
    """The file name of a bundle; ids are checked hex, so it can't traverse.

    Short on purpose: git adds `.lock` to the temp file, and Windows paths stop at 260 characters
    while the room's folder name alone is 64. The receiver checks the sha256, so a name clash
    could only fail a download.
    """
    return f"{repo_id[:8]}-{commit[:16]}.bundle"


def _digest(path: Path) -> tuple[int, str]:
    """(size, sha256 hex) of a file, read in blocks."""
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(_HASH_BLOCK):
            sha.update(block)
    return path.stat().st_size, sha.hexdigest()


def create_bundle(repo: LinkedRepo, ref: str, out_dir: Path) -> Offer:
    """Bundle the one-commit snapshot at `ref` (reusing the file if it exists) and describe it.

    Raises:
        BundleError: `ref` isn't one commit on one parent, git failed, or the file is over
            MAX_BUNDLE_BYTES (it is deleted).
    """
    root = Path(repo.path)
    try:
        parts = run_git(root, ["rev-list", "--parents", "-n1", ref]).split()
        if len(parts) != 2:
            raise BundleError("the snapshot isn't one commit on one parent")
        commit, base = parts
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / bundle_name(repo.id, commit)
        if not target.exists():
            temp = target.with_name(target.name + ".tmp")
            args = ["bundle", "create", "-q", str(temp), ref, f"^{base}"]
            run_git(root, args, timeout_s=BUNDLE_TIMEOUT_S)
            replace_file(temp, target)
        size, sha256 = _digest(target)
    except (GitError, OSError) as error:
        raise BundleError(f"can't make the bundle: {error}") from error
    if size > MAX_BUNDLE_BYTES:
        target.unlink(missing_ok=True)
        raise BundleError("your work in progress is bigger than 50 MB, so it isn't shared")
    return Offer(repo.id, commit, base, size, sha256)


def read_chunk(out_dir: Path, repo_id: str, commit: str, offset: int, length: int) -> bytes:
    """Up to `length` bytes of the bundle from `offset` (fewer at the end of the file).

    Raises:
        BundleError: no such bundle here, or `offset` is past its end.
    """
    path = out_dir / bundle_name(repo_id, commit)
    try:
        with path.open("rb") as handle:
            if offset > path.stat().st_size:
                raise BundleError("the offset is past the end of the bundle")
            handle.seek(offset)
            return handle.read(length)
    except OSError as error:
        raise BundleError("no such bundle") from error


def prune_out(out_dir: Path, keep: set[str]) -> None:
    """Delete every bundle and temp file in `out_dir` whose name isn't in `keep`."""
    if not out_dir.is_dir():
        return
    for path in out_dir.iterdir():
        if path.name not in keep and path.suffix in (".bundle", ".tmp"):
            path.unlink(missing_ok=True)
