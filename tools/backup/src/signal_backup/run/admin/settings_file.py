"""Write the target into backup.toml, keeping every other setting (comments are not kept)."""

import json
import tomllib

from signal_backup.errors import BackupError
from signal_backup.paths import BackupPaths


def save_target(paths: BackupPaths, kind: str, path: str) -> None:
    """Set [target] in backup.toml.

    Raises:
        BackupError: The file couldn't be read or written.
    """
    try:
        try:
            data = tomllib.loads(paths.settings_file.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            data = {}
        data["target"] = {"kind": kind, "path": path}
        paths.settings_file.write_text(_toml(data), encoding="utf-8")
    except (OSError, ValueError) as error:
        raise BackupError(f"couldn't save backup.toml: {error}") from error


def _toml(data: dict) -> str:
    """Tables of text, numbers and lists of text, which is all backup.toml holds. JSON writes
    each of those the way TOML reads them.
    """
    lines = []
    for name, table in data.items():
        lines.append(f"[{name}]")
        lines += [
            f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in table.items()
        ]
    return "".join(f"{line}\n" for line in lines)
