"""Bundle a repo's commits that the remote's default branch doesn't have.

The source repo is only read: the refs the bundle needs are made in a throwaway bare repo that
borrows the source's objects.
"""

import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from signal_backup import proc
from signal_backup.errors import BackupError

GIT_TIMEOUT_S = 3600.0
# A private job's branch (tools/sessions): its text never leaves this PC.
_PRIVATE_BRANCH = r"mgr/private-s-[0-9a-f]{8}"
# The whole ref name, so a branch that only starts or ends like one is ordinary.
_PRIVATE_REF = re.compile(rf"(?:refs/(?:heads|remotes/[^/]+)/)?{_PRIVATE_BRANCH}")
# Only git's own prefix: the rest of the message quotes a commit's subject.
_PRIVATE_STASH = re.compile(rf"(?:WIP on|On) {_PRIVATE_BRANCH}:")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
# git's own rule: a colon before any slash names a host. `C:\` and `C:/` are drives.
_HOST_PATH = re.compile(r"(?![A-Za-z]:[\\/])[^/\\]+:")
_DEFAULT_REFS = (
    "refs/remotes/origin/HEAD",
    "refs/remotes/origin/main",
    "refs/remotes/origin/master",
)


def is_private_branch(name: str) -> bool:
    """Whether a ref is a private job's branch."""
    return _PRIVATE_REF.fullmatch(name) is not None


def is_private_stash(message: str) -> bool:
    """Whether a stash entry was made on a private job's branch."""
    return _PRIVATE_STASH.match(message) is not None


def try_git(folder: Path, *args: str) -> proc.Done:
    """Run `git -C folder`, never taking a lock that would write to the repo."""
    command = ["git", "-C", str(folder), *args]
    return proc.run_program(command, env={"GIT_OPTIONAL_LOCKS": "0"}, timeout_s=GIT_TIMEOUT_S)


def run_git(folder: Path, *args: str) -> str:
    """`try_git`'s output.

    Raises:
        BackupError: git failed.
    """
    done = try_git(folder, *args)
    if done.code != 0:
        last = done.err.strip().splitlines()[-1:] or [f"exit code {done.code}"]
        raise BackupError(f"git {args[0]} failed: {last[0][:200]}")
    return done.out


def require_own_repo(folder: Path) -> None:
    """git walks up from a broken repo to the one around it, which would pass for it.

    Raises:
        BackupError: git failed, or reads another repo there.
        OSError: The folder git named couldn't be looked at.
    """
    top = run_git(folder, "rev-parse", "--show-toplevel").removesuffix("\n")
    if not os.path.samefile(top, folder):
        raise BackupError(f"git can't read the repo in {folder}; it finds {top} instead")


@dataclass(frozen=True)
class Bundle:
    """What was bundled.

    Attributes:
        default_sha: The remote's default branch, "" if there's none.
        refs: The refs the bundle was asked for, by their names in it.
    """

    default_sha: str
    refs: dict[str, str]


def _is_on_this_pc(repo: Path) -> bool:
    """Whether origin is a folder here, so what it has goes down with the same disk.

    Told by the address alone, since the folder may be away: everything is one but `scheme://`
    (bar `file://`) and `host:path`.
    """
    url = try_git(repo, "remote", "get-url", "origin").out.strip()
    if url.startswith("file://"):
        return True
    return bool(url) and not (_SCHEME.match(url) or _HOST_PATH.match(url))


def _default_sha(repo: Path, is_local: bool) -> str:
    """The remote's default branch, or "" when there's nothing safely elsewhere."""
    if is_local:
        return ""
    for ref in _DEFAULT_REFS:
        done = try_git(repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}")
        if done.code == 0:
            return done.out.strip()
    return ""


def _wanted_refs(repo: Path, worktree_heads: list[str], is_local: bool) -> dict[str, str]:
    """Branches, tags, other local refs, every stash entry and every worktree's HEAD; with an
    origin on this PC, the remote-tracking branches too.
    """
    refs: dict[str, str] = {}
    listing = run_git(
        repo, "for-each-ref", "--format=%(objectname) %(objecttype)%(*objecttype) %(refname)"
    )
    for line in listing.splitlines():
        sha, kind, name = line.split(" ", 2)
        is_remote = name.startswith("refs/remotes/")
        is_wanted = kind in ("commit", "tagcommit") and not is_private_branch(name)
        if (is_remote and not is_local) or not is_wanted:
            continue
        if not name.startswith(("refs/heads/", "refs/tags/", "refs/remotes/")):
            name = "refs/other/" + name.removeprefix("refs/")
        refs[name] = sha
    if "refs/other/stash" in refs:
        del refs["refs/other/stash"]  # it's the first stash entry below
        # The reflog's message can be renamed (`git stash store -m`), so the commit's own
        # subject is asked too.
        listed = run_git(repo, "log", "-g", "--format=%H%x00%gs%x00%s", "refs/stash").splitlines()
        stashes = (line.split("\0") for line in listed)
        entries = [sha for sha, *said in stashes if not any(map(is_private_stash, said))]
        refs.update({f"refs/stash-entries/{n}": sha for n, sha in enumerate(entries)})
    heads = (sha for sha in worktree_heads if sha.strip("0"))
    refs.update({f"refs/worktrees/{n}": sha for n, sha in enumerate(heads)})
    return refs


def _make_bare(repo: Path, bare: Path, refs: dict[str, str]) -> None:
    """A bare repo with `refs` and no objects of its own."""
    common = Path(run_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    objects_format = run_git(repo, "rev-parse", "--show-object-format").strip()
    run_git(bare.parent, "init", "-q", "--bare", f"--object-format={objects_format}", str(bare))
    alternates = bare / "objects" / "info" / "alternates"
    alternates.parent.mkdir(parents=True, exist_ok=True)
    alternates.write_bytes((common / "objects").as_posix().encode("utf-8") + b"\n")
    if (common / "shallow").is_file():
        shutil.copyfile(common / "shallow", bare / "shallow")
    packed = "".join(f"{sha} {name}\n" for name, sha in sorted(refs.items(), key=lambda r: r[0]))
    (bare / "packed-refs").write_bytes(packed.encode("utf-8"))


def _remove_tree(folder: Path) -> None:
    """rmtree that also removes git's read-only files on Windows."""

    def make_writable(function, path, error) -> None:
        os.chmod(path, stat.S_IWRITE)
        function(path)

    if folder.exists():
        shutil.rmtree(folder, onexc=make_writable)


def stage_bundle(repo: Path, out: Path, worktree_heads: list[str]) -> Bundle:
    """Write `out` with every unpushed commit; no file if there's none.

    Args:
        repo: The repo's main checkout.
        out: The bundle to write.
        worktree_heads: The HEAD of each of its worktrees.

    Raises:
        BackupError: git failed or the bundle doesn't verify.
    """
    bare = out.with_name(out.name + ".bare")
    is_local = _is_on_this_pc(repo)
    default = _default_sha(repo, is_local)
    refs = _wanted_refs(repo, worktree_heads, is_local)
    exclude = ["--not", default] if default else []
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        _make_bare(repo, bare, refs)
        if int(run_git(bare, "rev-list", "--count", "--all", *exclude)):
            run_git(bare, "bundle", "create", str(out), "--all", *exclude)
            run_git(repo, "bundle", "verify", str(out))
    except OSError as error:
        raise BackupError(f"couldn't write the bundle: {error}") from error
    finally:
        _remove_tree(bare)
    return Bundle(default, refs)
