"""skip_reason: which pending life/ files the life sync must leave alone, and why.

The sync commits in the main checkout without review, so it only takes plain
notes: no lock or temp files, nothing secret-looking, no media or archives, no
big files, nothing still being written, and nothing the job runner commits itself.
"""

import fnmatch
from pathlib import PurePosixPath

MAX_FILE_BYTES = 5 * 1024 * 1024
QUIET_S = 60.0
# A passing skip: the file is committed on a later pass, so the daemon doesn't warn about it.
RECENT_CHANGE_REASON = "changed in the last minute"
LIFE_PREFIX = "life/"
# The job runner commits and pushes this folder itself; syncing it would starve its own commit.
OWNED_PREFIXES = ("life/areas/job-search/",)
TEMP_PATTERNS = (
    "~$*",
    ".~lock.*",
    "*.tmp",
    "*.temp",
    "*.swp",
    "*.swo",
    "*~",
    "*.crdownload",
    "*.part",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
)
SECRET_PATTERNS = (
    ".env",
    ".env.*",
    "*.env",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "id_rsa*",
    "id_ed25519*",
    "*.kdbx",
    "*secret*",
    "*credential*",
    "*token*",
)
MEDIA_SUFFIXES = frozenset(
    {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wav", ".mp3", ".m4a", ".flac"}
    | {".zip", ".7z", ".rar", ".iso", ".exe", ".msi"}
)


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    """Whether the lower-cased base name matches any glob (case-insensitive)."""
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern.lower()) for pattern in patterns)


def skip_reason(path: str, size: int | None, modified_at: float | None, now: float) -> str | None:
    """Why the sync must leave a path alone, or None to commit it.

    Args:
        path: Repo-relative, "/"-separated.
        size: Bytes, or None for a deleted file.
        modified_at: Modification time (epoch seconds), or None for a deleted file.
        now: The current time (epoch seconds).

    Returns:
        A short reason, or None. A deleted file is committed unless a name or
        folder rule matches (size and age say nothing about a file that's gone).
    """
    if not path.startswith(LIFE_PREFIX):
        return "outside life/"
    if path.startswith(OWNED_PREFIXES):
        return "the job runner commits it"
    name = PurePosixPath(path).name
    if _matches(name, TEMP_PATTERNS):
        return "temporary file"
    if _matches(name, SECRET_PATTERNS):
        return "looks like a secret"
    if PurePosixPath(path).suffix.lower() in MEDIA_SUFFIXES:
        return "media or archive"
    if size is None or modified_at is None:
        return None
    if size > MAX_FILE_BYTES:
        return "over 5 MB"
    if now - modified_at < QUIET_S:
        return RECENT_CHANGE_REASON
    return None
