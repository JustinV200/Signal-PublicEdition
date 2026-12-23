"""backup.toml: the target, extra folders and when the nightly run is due."""

import os
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.paths import BackupPaths

TARGET_KINDS = ("folder", "proton")
DEFAULT_AFTER_HOUR = 3
DEFAULT_READBACK_MB = 500
DEFAULT_CHATS_DAYS = 14
DEFAULT_CAP_GB = 20
_KEYS = {
    "target": {"kind", "path"},
    "sources": {"extra_paths", "exclude", "repo_roots"},
    "run": {"after_hour", "readback_mb"},
    "keep": {"chats_days", "cap_gb"},
}


@dataclass(frozen=True)
class Settings:
    """What backup.toml says, with the defaults filled in. `target_path` "" means not set."""

    target_kind: str = "folder"
    target_path: str = ""
    extra_paths: tuple[Path, ...] = ()
    exclude: tuple[Path, ...] = ()
    repo_roots: tuple[Path, ...] = ()
    after_hour: int = DEFAULT_AFTER_HOUR
    readback_mb: int = DEFAULT_READBACK_MB
    chats_days: int = DEFAULT_CHATS_DAYS
    cap_gb: int = DEFAULT_CAP_GB


def load_settings(paths: BackupPaths) -> Settings:
    """Read and check backup.toml; the defaults if there is none.

    Raises:
        BackupError: It can't be read, has an unknown key or a bad value.
    """
    try:
        data = tomllib.loads(paths.settings_file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as error:
        raise BackupError(f"backup.toml can't be read: {error}") from error
    _check_keys(data)
    target, sources, run, keep = (data.get(name, {}) for name in _KEYS)
    repo_roots = _folders(sources, "repo_roots")
    settings = Settings(
        target_kind=target.get("kind", "folder"),
        target_path=target.get("path", ""),
        extra_paths=_folders(sources, "extra_paths"),
        exclude=_folders(sources, "exclude"),
        repo_roots=repo_roots or (paths.repo_root.parent,),
        after_hour=_number(run, "after_hour", DEFAULT_AFTER_HOUR, range(24)),
        readback_mb=_number(run, "readback_mb", DEFAULT_READBACK_MB, range(1, 1_000_000)),
        chats_days=_number(keep, "chats_days", DEFAULT_CHATS_DAYS, range(3651)),
        cap_gb=_number(keep, "cap_gb", DEFAULT_CAP_GB, range(1, 100_001)),
    )
    _check_target(settings)
    return settings


def check_target_apart(settings: Settings, folders: Iterable[Path]) -> None:
    """Refuse a folder target inside a backed-up folder, or a backed-up folder inside it.

    Raises:
        BackupError: The two overlap.
    """
    if settings.target_kind != "folder" or not settings.target_path:
        return
    target = _resolved(Path(settings.target_path))
    for folder in map(_resolved, folders):
        if target.is_relative_to(folder) or folder.is_relative_to(target):
            raise BackupError(f"the target {target} and the backed-up {folder} overlap")


def _resolved(path: Path) -> Path:
    """Links followed and, on Windows, case folded."""
    return Path(os.path.normcase(path.resolve()))


def _check_keys(data: dict) -> None:
    for name, table in data.items():
        if name not in _KEYS or not isinstance(table, dict):
            raise BackupError(f"backup.toml: unknown setting [{name}]")
        if unknown := set(table) - _KEYS[name]:
            raise BackupError(f"backup.toml: unknown key in [{name}]: {sorted(unknown)[0]}")


def _check_target(settings: Settings) -> None:
    if settings.target_kind not in TARGET_KINDS:
        raise BackupError('backup.toml: target kind must be "folder" or "proton"')
    path = settings.target_path
    if not isinstance(path, str):
        raise BackupError("backup.toml: target path must be text")
    if not path:
        return
    if settings.target_kind == "folder" and not Path(path).is_absolute():
        raise BackupError("backup.toml: a folder target needs an absolute path")
    if settings.target_kind == "proton" and not path.startswith("/"):
        raise BackupError('backup.toml: a proton target path starts with "/", as "/my-files"')


def _folders(table: dict, key: str) -> tuple[Path, ...]:
    values = table.get(key, [])
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise BackupError(f"backup.toml: {key} must be a list of folders")
    folders = tuple(Path(value) for value in values)
    if not all(folder.is_absolute() for folder in folders):
        raise BackupError(f"backup.toml: every entry of {key} must be an absolute path")
    return folders


def _number(table: dict, key: str, default: int, allowed: range) -> int:
    value = table.get(key, default)
    if type(value) is not int or value not in allowed:
        raise BackupError(
            f"backup.toml: {key} must be a whole number from {allowed.start} to {allowed.stop - 1}"
        )
    return value
