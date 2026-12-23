"""Settings and their TOML loader: the send dialog and the attachment limits.

The file is optional. Unknown sections or keys are an error, so a typo such as
`confrim = false` can't silently leave a setting at a value the owner didn't mean.
Folder paths are relative to tools/mail (or absolute: drive paths on Windows);
network shares and device paths are refused, so checking a file never opens an SMB link.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mail_tool.config.paths import CONFIG_PATH
from mail_tool.errors import SetupError

_KNOWN_KEYS = {
    "send": {"confirm"},
    "uploads": {"roots", "max_mb"},
    "downloads": {"folder", "max_mb", "extensions"},
}
# Gmail's own limit on a message's attachments.
GMAIL_MAX_MB = 25.0
# Base64 makes attachments about a third bigger in the sent message, and Gmail's
# 25 MB applies to that, so files totalling much more than 18 MB are refused.
UPLOAD_DEFAULT_MB = 18.0
# A value starting with two separators is a UNC share or a \\?\ / \\.\ device path.
_NETWORK_OR_DEVICE = re.compile(r"^[\\/]{2}")
_EXTENSION = re.compile(r"\.[a-z0-9]{1,16}")


@dataclass(frozen=True)
class UploadSettings:
    """Which local files mail_draft may attach.

    Attributes:
        roots: Folders a file must be inside, relative to tools/mail: the repo's life/.
        max_mb: The cap on all of one draft's attachments together (see UPLOAD_DEFAULT_MB).
    """

    roots: tuple[str, ...] = ("../../life",)
    max_mb: float = UPLOAD_DEFAULT_MB


@dataclass(frozen=True)
class DownloadSettings:
    """Where mail_attachment saves files, how big they may be, and which types.

    Attributes:
        folder: Relative to tools/mail. Gitignored.
        max_mb: A bigger attachment is refused before it's fetched.
        extensions: Lower-case suffixes allowed. Macro-enabled Office files and
            executables aren't in the default list, so they're refused.
    """

    folder: str = ".downloads"
    max_mb: float = GMAIL_MAX_MB
    extensions: tuple[str, ...] = (
        ".xlsx", ".pptx", ".docx", ".pdf", ".csv", ".txt", ".png", ".jpg",
    )  # fmt: skip


@dataclass(frozen=True)
class Settings:
    """Mail tool settings.

    Attributes:
        send_confirm: Ask the owner in an Allow/Deny dialog before sending a draft.
        uploads: Attachment rules for drafts.
        downloads: Rules for saving received attachments.
    """

    send_confirm: bool = True
    uploads: UploadSettings = field(default_factory=UploadSettings)
    downloads: DownloadSettings = field(default_factory=DownloadSettings)


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    """Read settings from TOML, or return the defaults when the file doesn't exist.

    Args:
        path: The config file.

    Returns:
        The validated settings.

    Raises:
        SetupError: The file is unreadable, not TOML, or has an unknown or mistyped key.
    """
    if not path.is_file():
        return Settings()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise SetupError(f"Can't read {path}: {error}") from error
    _check_keys(data, path)
    send, uploads, downloads = (data.get(name, {}) for name in ("send", "uploads", "downloads"))
    confirm = send.get("confirm", True)
    if not isinstance(confirm, bool):
        raise SetupError(f"{path}: [send] confirm must be true or false")
    upload_defaults, download_defaults = UploadSettings(), DownloadSettings()
    return Settings(
        send_confirm=confirm,
        uploads=UploadSettings(
            roots=tuple(
                _folder(root, path) for root in _strings(uploads, "roots", upload_defaults.roots)
            ),
            max_mb=_megabytes(uploads, upload_defaults.max_mb, path),
        ),
        downloads=DownloadSettings(
            folder=_folder(downloads.get("folder", download_defaults.folder), path),
            max_mb=_megabytes(downloads, download_defaults.max_mb, path),
            extensions=_extensions(downloads, download_defaults.extensions, path),
        ),
    )


def _check_keys(data: dict[str, Any], path: Path) -> None:
    """Reject any section or key this tool doesn't know."""
    for section, table in data.items():
        if section not in _KNOWN_KEYS or not isinstance(table, dict):
            raise SetupError(f"{path}: unknown section [{section}]")
        unknown = set(table) - _KNOWN_KEYS[section]
        if unknown:
            raise SetupError(f"{path}: unknown key(s) in [{section}]: {', '.join(sorted(unknown))}")


def _strings(table: dict[str, Any], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """A list-of-strings value, or the default. Raises SetupError for any other type."""
    value = table.get(key, list(default))
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SetupError(f"{key} must be a list of strings")
    return tuple(value)


def _folder(value: object, path: Path) -> str:
    """A folder setting: a non-empty local path, never a network share or device path."""
    if not isinstance(value, str) or not value.strip() or _NETWORK_OR_DEVICE.match(value):
        raise SetupError(f"{path}: {value!r} must be a local folder (no network share)")
    return value


def _megabytes(table: dict[str, Any], default: float, path: Path) -> float:
    """max_mb: a positive number, at most Gmail's limit."""
    value = table.get("max_mb", default)
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    if not is_number or not 0 < value <= GMAIL_MAX_MB:
        raise SetupError(f"{path}: max_mb must be a number above 0 and at most {GMAIL_MAX_MB:g}")
    return float(value)


def _extensions(table: dict[str, Any], default: tuple[str, ...], path: Path) -> tuple[str, ...]:
    """[downloads] extensions: suffixes such as ".pdf", stored lower-case."""
    extensions = tuple(item.lower() for item in _strings(table, "extensions", default))
    if not all(_EXTENSION.fullmatch(item) for item in extensions):
        raise SetupError(f'{path}: [downloads] extensions must look like ".pdf"')
    return extensions
