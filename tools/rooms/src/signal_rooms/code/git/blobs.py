"""Raw blob contents from a repo's object store, with no checkout and no filter.

Part of code/git. `git cat-file --batch` prints objects exactly as stored, so no smudge filter
(git-crypt, LFS) can decrypt, run a program or download. Ids go in from a temp file and stdout
goes straight into the caller's file, so there are no pipes to fill and deadlock.
"""

import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import BinaryIO

from signal_rooms.code.git.runner import NO_WINDOW, GitError, git_command, git_env

# Never fetch a missing object from a remote, and never read a replaced one.
OBJECT_ENV = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
BLOB_TIMEOUT_S = 60


def _cat_file(repo: Path, mode: str, ids: BinaryIO, out: BinaryIO, timeout_s: float) -> None:
    """Run `git cat-file <mode>` with `ids` on stdin and `out` as stdout."""
    ids.seek(0)
    try:
        done = subprocess.run(
            git_command(repo, ["cat-file", mode]),
            stdin=ids,
            stdout=out,
            stderr=subprocess.PIPE,
            timeout=timeout_s,
            env=git_env(OBJECT_ENV),
            check=False,
            creationflags=NO_WINDOW,
        )
    except FileNotFoundError as error:
        raise GitError("git isn't installed (or isn't on PATH)") from error
    except subprocess.TimeoutExpired as error:
        raise GitError(f"git cat-file took longer than {timeout_s:g} s") from error
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise GitError(lines[-1] if lines else f"git exited with {done.returncode}")


def read_blobs(
    repo: Path, oids: Sequence[str], out: BinaryIO, timeout_s: float = BLOB_TIMEOUT_S
) -> None:
    """Write `<oid> blob <size>\\n<raw bytes>\\n` for each id, in order, into `out`.

    Args:
        repo: The folder git runs in.
        oids: Object ids.
        out: A real file (it needs a file descriptor).
        timeout_s: Seconds before each git call is abandoned.

    Raises:
        GitError: an object is missing, or git failed or timed out.
    """
    with tempfile.TemporaryFile() as ids, tempfile.TemporaryFile() as listing:
        ids.write("".join(f"{oid}\n" for oid in oids).encode("ascii"))
        ids.flush()
        # --batch exits 0 for a missing object, so look for that first.
        _cat_file(repo, "--batch-check", ids, listing, timeout_s)
        listing.seek(0)
        if any(line.rstrip().endswith(b" missing") for line in listing):
            raise GitError("an object is missing from the repo")
        out.flush()
        _cat_file(repo, "--batch", ids, out, timeout_s)
