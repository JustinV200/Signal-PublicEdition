"""Save a note's attachment into life/areas/job-search/attachments/, safely.

The route streams the body here with its own 5 MB cap (the app-wide 64 KB limit applies only
to `request.read()`). A saved file is named `<date>-<clean stem><ext>`, is never an overwrite,
and never lands outside the attachments folder. Only four extensions pass, each with a content
check, so a renamed program can't ride in.
"""

import contextlib
import re
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Protocol

MAX_ATTACH_BYTES = 5 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
MAX_SUFFIX_TRIES = 99
# The note's file-name pattern allows 80 chars before the extension: leave room for "-99".
MAX_STEM_CHARS = 80 - len(f"-{MAX_SUFFIX_TRIES}")
# extension -> the bytes the file must start with; None: must be UTF-8 text with no NUL.
ALLOWED: dict[str, bytes | None] = {
    ".pdf": b"%PDF-",
    ".docx": b"PK\x03\x04",
    ".md": None,
    ".txt": None,
}
FORBIDDEN_NAME_CHARS = ("/", "\\", ":")
UNSAFE_RUN = re.compile(r"[^A-Za-z0-9._-]+")
DASH_RUN = re.compile(r"-{2,}")


class AttachRefused(ValueError):
    """The upload can't be saved; the words say why (the route answers 400)."""


class AttachTooLarge(AttachRefused):
    """The upload is over the size cap (the route answers 413)."""


class ChunkStream(Protocol):
    """What the route's `request.content` offers."""

    def iter_chunked(self, n: int) -> AsyncIterator[bytes]: ...


def safe_name(raw: str, today: date) -> str:
    """`<YYYY-MM-DD>-<stem><ext>` for an uploaded file name.

    Only a bare name passes (no folder, drive or `..`). Characters outside `[A-Za-z0-9._-]`
    become `-`, repeats collapse, the stem is cut to MAX_STEM_CHARS (room for a `-N` suffix) and the
    extension is case-folded.

    Raises:
        AttachRefused: An empty name, a path, or an extension that isn't allowed.
    """
    if not raw or raw == ".." or any(char in raw for char in FORBIDDEN_NAME_CHARS):
        raise AttachRefused("the file name must be a plain name, not a path")
    stem, dot, extension = raw.rpartition(".")
    suffix = f".{extension.casefold()}"
    if not dot or suffix not in ALLOWED:
        raise AttachRefused(f"only {', '.join(ALLOWED)} files can be attached")
    clean = DASH_RUN.sub("-", UNSAFE_RUN.sub("-", stem)).lstrip(".").strip("-.")
    if not clean:
        raise AttachRefused("the file name has nothing usable in it")
    return f"{today.isoformat()}-{clean[:MAX_STEM_CHARS].rstrip('-.')}{suffix}"


def _check_content(data: bytes, suffix: str) -> None:
    """Raise AttachRefused unless `data` looks like what its extension says."""
    magic = ALLOWED[suffix]
    if magic is not None:
        if not data.startswith(magic):
            raise AttachRefused(f"that isn't a real {suffix} file")
        return
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise AttachRefused(f"a {suffix} file must be UTF-8 text") from error
    if "\x00" in text:
        raise AttachRefused(f"a {suffix} file must be plain text")


async def _read_capped(stream: ChunkStream, declared_length: int | None) -> bytes:
    """The whole body, refusing past MAX_ATTACH_BYTES (a declared length is refused unread)."""
    too_large = AttachTooLarge(f"files can be at most {MAX_ATTACH_BYTES // (1024 * 1024)} MB")
    if declared_length is not None and declared_length > MAX_ATTACH_BYTES:
        raise too_large
    data = bytearray()
    async for chunk in stream.iter_chunked(CHUNK_BYTES):
        data += chunk
        if len(data) > MAX_ATTACH_BYTES:
            raise too_large
    if not data:
        raise AttachRefused("the file is empty")
    return bytes(data)


def _write_new(attach_dir: Path, name: str, data: bytes) -> str:
    """Write `data` to `name` (or `-2`, `-3`... before the extension), never overwriting."""
    root = attach_dir.resolve()
    attach_dir.mkdir(parents=True, exist_ok=True)
    stem, suffix = name[: name.rindex(".")], name[name.rindex(".") :]
    for number in range(1, MAX_SUFFIX_TRIES + 1):
        candidate = name if number == 1 else f"{stem}-{number}{suffix}"
        path = attach_dir / candidate
        if path.resolve().parent != root:
            raise AttachRefused("that name would leave the attachments folder")
        try:
            handle = path.open("xb")
        except FileExistsError:
            continue
        try:
            with handle:
                handle.write(data)
        except OSError:
            # The write failed: drop our partial file once the handle is closed (Windows can't
            # delete an open file). A failed unlink must not hide the write error.
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)
            raise
        return candidate
    raise AttachRefused("too many files with that name; rename it")


async def save_attachment(
    stream: ChunkStream, declared_length: int | None, name: str, attach_dir: Path
) -> str:
    """Save the streamed body as `name` (from `safe_name`) in `attach_dir`.

    Returns:
        The saved file's name (`name`, or with `-2`, `-3`... when it already existed).

    Raises:
        AttachTooLarge: Over 5 MB (by the declared length, or once the stream passes it).
        AttachRefused: Empty, not what its extension says, or no free name.
        OSError: The disk write failed (the partial file is removed).
    """
    data = await _read_capped(stream, declared_length)
    _check_content(data, name[name.rindex(".") :])
    return _write_new(attach_dir, name, data)
