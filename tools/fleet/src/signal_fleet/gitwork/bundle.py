"""A repository as one file: written on the old PC, checked and fetched on the new one."""

import tempfile
from pathlib import Path

from signal_fleet.gitwork.git import run_git


def write_bundle(repo: Path, migration: str, out: Path) -> None:
    """Write every ref of `repo`, the temporary ones of `migration` included, to `out`.

    Raises:
        GitError: git couldn't write it (no room, a damaged repository).
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    run_git(repo, "bundle", "create", str(out), "--all")


def verify_bundle(bundle: Path) -> None:
    """Check that the bundle can be fetched, for a repository that isn't on this PC yet.

    `bundle verify` passes a shallow clone's bundle, whose history can't be fetched, so this
    fetches it into a scratch repository beside it (the system's temp folder may be small).

    Raises:
        GitError: it can't.
    """
    with tempfile.TemporaryDirectory(
        prefix="fleet-verify-", dir=bundle.parent, ignore_cleanup_errors=True
    ) as scratch:
        run_git(Path(scratch), "init", "--bare", "-q")
        run_git(Path(scratch), "fetch", "-q", str(bundle), "+refs/*:refs/*")


def fetch_bundle(repo: Path, bundle: Path, migration: str) -> None:
    """Put the bundle's commits into `repo` under refs/fleet/<migration>/ and nowhere else.

    Raises:
        GitError: the bundle is damaged or the repository can't be written.
    """
    own = f"refs/fleet/{migration}"
    run_git(repo, "bundle", "verify", str(bundle))
    refspecs = [f"+{own}/*:{own}/*"]
    refspecs += [f"+refs/{kind}/*:{own}/{kind}/*" for kind in ("heads", "tags", "remotes")]
    run_git(repo, "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(bundle), *refspecs)
