"""Downloads the trained model into a folder, checked and never half-written.

Each file goes to `<name>.part` beside its target and is moved into place only after its
size and sha256 match, so a break leaves no bad model. A later run resumes the .part
file (or starts over if the server can't resume). Standard library only.
"""

import errno
import hashlib
import os
import shutil
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from keyforge.model_download.lock import AlreadyRunning, download_lock, touch
from keyforge.model_download.release import BASE_URL, FILES, ModelFile

CHUNK_BYTES = 64 * 1024  # small, so a slow download still touches its lock in time
TIMEOUT_SECONDS = 30
BYTES_PER_MB = 1_000_000
# Progress lines are printed every this many percent.
PROGRESS_STEP_PERCENT = 5
PART_SUFFIX = ".part"


class DownloadError(Exception):
    """The download can't finish; the message says why in plain words."""


def sha256_of(path: Path) -> str:
    """The file's sha256 as lowercase hex."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def matches(path: Path, wanted: ModelFile) -> bool:
    """Whether the file at `path` is exactly `wanted` (size first, so a wrong file is quick)."""
    if not path.is_file() or path.stat().st_size != wanted.size:
        return False
    return sha256_of(path) == wanted.sha256


def download_model(
    model_dir: Path,
    replace: bool = False,
    keep_existing: bool = False,
    base_url: str = BASE_URL,
    files: tuple[ModelFile, ...] = FILES,
    say: Callable[[str], None] = print,
) -> None:
    """Download the model files into `model_dir`, leaving files that already match alone.

    Args:
        model_dir: The folder for the files (made if missing).
        replace: Overwrite an existing file that isn't the published one (someone's own).
        keep_existing: If both files are already there, whatever they are, keep them and
            finish quietly (setup uses this: someone's own model counts as done).
        base_url: Folder URL the files are under.
        files: The files with their sizes and hashes.
        say: Prints a line to the user.

    Raises:
        DownloadError: A different model is there (and replace is off), no network, a full
            disk, a wrong checksum, or the server refused.
    """
    if keep_existing and all((model_dir / f.name).is_file() for f in files):
        say(f"A model is already in {model_dir}; keeping it.")
        return
    todo = _files_to_fetch(model_dir, replace, files, say)
    if not todo:
        say("The trained model is already here and correct. Nothing to download.")
        return
    total_mb = round(sum(f.size for f in todo) / BYTES_PER_MB)
    say(f"Downloading the trained model ({total_mb} MB) into {model_dir}")
    model_dir.mkdir(parents=True, exist_ok=True)
    _require_space(model_dir, todo)
    for wanted in todo:
        _fetch_one(model_dir, wanted, base_url, say)
    say("Done: the trained model is ready.")


def _files_to_fetch(
    model_dir: Path, replace: bool, files: tuple[ModelFile, ...], say: Callable[[str], None]
) -> list[ModelFile]:
    """The files that still need fetching; stops before any download if one is someone's own."""
    todo = []
    for wanted in files:
        target = model_dir / wanted.name
        if matches(target, wanted):
            say(f"{wanted.name}: already correct, left alone.")
        elif target.exists() and not replace:
            raise DownloadError(
                f"{target} is not the published model (it may be your own), so nothing was "
                "changed. Run again with --replace to overwrite it."
            )
        else:
            todo.append(wanted)
    return todo


def _require_space(model_dir: Path, todo: list[ModelFile]) -> None:
    """Fail up front if the drive can't hold what is left to download."""
    already = sum(_part_size(model_dir / f.name) for f in todo)
    needed = sum(f.size for f in todo) - already
    free = shutil.disk_usage(model_dir).free
    if free < needed:
        raise DownloadError(
            f"Not enough free disk space in {model_dir}: need {needed // BYTES_PER_MB} MB, "
            f"have {free // BYTES_PER_MB} MB. Free some space and run again."
        )


def _part_size(target: Path) -> int:
    """Bytes of a half-finished download of `target`, or 0."""
    part = target.with_name(target.name + PART_SUFFIX)
    return part.stat().st_size if part.is_file() else 0


def _fetch_one(
    model_dir: Path, wanted: ModelFile, base_url: str, say: Callable[[str], None]
) -> None:
    """Download one file to its .part, check it, then move it into place."""
    target = model_dir / wanted.name
    part = target.with_name(target.name + PART_SUFFIX)
    have = part.stat().st_size if part.is_file() else 0
    if have > wanted.size:  # not ours; start over
        part.unlink()
        have = 0
    try:
        with download_lock(part) as lock:
            if have < wanted.size:
                _stream(f"{base_url}/{wanted.name}", part, have, wanted, say, lock)
    except AlreadyRunning as error:
        raise DownloadError(
            f"Another download of {wanted.name} is already running. Wait for it to finish."
        ) from error
    except urllib.error.HTTPError as error:
        raise DownloadError(
            f"The download server answered {error.code} for {wanted.name}."
        ) from error
    except urllib.error.URLError as error:
        raise DownloadError(
            f"Can't reach the download server ({error.reason}). Check your internet "
            "connection and run again; it picks up where it stopped."
        ) from error
    except (TimeoutError, ConnectionError) as error:
        raise DownloadError(
            "The connection broke or timed out. Run again; it picks up where it stopped."
        ) from error
    except OSError as error:
        raise DownloadError(_os_words(error, model_dir)) from error
    _verify_and_move(part, target, wanted)


def _stream(
    url: str, part: Path, have: int, wanted: ModelFile, say: Callable[[str], None], lock: Path
) -> None:
    """Append the file's bytes to `part`, resuming at `have` when the server allows it.

    Raises:
        DownloadError: More bytes arrived than the file's size (part is deleted).
    """
    request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
    with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:
        resumed = have > 0 and response.status == 206
        if resumed and not _starts_at(response.headers.get("Content-Range"), have):
            return _stream(url, part, 0, wanted, say, lock)  # wrong offset: start over
        if have and not resumed:
            say(f"{wanted.name}: the server can't resume, starting again.")
        done = have if resumed else 0
        say(
            f"{wanted.name}: {'resuming at' if resumed else 'downloading,'} "
            f"{wanted.size // BYTES_PER_MB} MB total"
        )
        last_percent = done * 100 // wanted.size
        with part.open("ab" if resumed else "wb") as out:
            while chunk := response.read(CHUNK_BYTES):
                done += len(chunk)
                if done > wanted.size:  # a server sending too much: stop now
                    break
                out.write(chunk)
                touch(lock)
                percent = done * 100 // wanted.size
                if percent >= last_percent + PROGRESS_STEP_PERCENT:
                    last_percent = percent
                    say(
                        f"{wanted.name}: {percent}% ({done // BYTES_PER_MB} of "
                        f"{wanted.size // BYTES_PER_MB} MB)"
                    )
    if done > wanted.size:
        part.unlink(missing_ok=True)
        raise DownloadError(
            f"{wanted.name}: the server sent more data than expected, so it was thrown away."
        )


def _starts_at(content_range: str | None, have: int) -> bool:
    """Whether a Content-Range header like `bytes 100-999/1000` starts at `have`."""
    return bool(content_range) and content_range.startswith(f"bytes {have}-")


class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """Follows redirects, but never to anything that isn't https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError(f"refused a redirect to a non-https address ({newurl})")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_HttpsOnlyRedirects)


def _verify_and_move(part: Path, target: Path, wanted: ModelFile) -> None:
    """Move `part` over `target` only if size and sha256 match; otherwise delete it."""
    size = part.stat().st_size
    if size < wanted.size:
        raise DownloadError(
            f"{wanted.name} stopped early ({size} of {wanted.size} bytes). "
            "Run again; it picks up where it stopped."
        )
    if size > wanted.size or sha256_of(part) != wanted.sha256:
        part.unlink()
        raise DownloadError(
            f"{wanted.name} downloaded but its checksum is wrong, so it was thrown away. "
            "Run again; if it keeps happening, the download may be corrupted on the way."
        )
    os.replace(part, target)


def _os_words(error: OSError, model_dir: Path) -> str:
    """Plain words for a disk error."""
    if error.errno == errno.ENOSPC:
        return (
            f"The disk is full, so the download stopped. Free some space in {model_dir} "
            "and run again."
        )
    return f"Can't write in {model_dir}: {error.strerror or error}."
