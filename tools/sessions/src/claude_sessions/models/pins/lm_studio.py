"""Finding LM Studio's file for a model: its API gives none, so `lms` on this PC does.

`lms ls --json` and `lms ps --json` only read; nothing here loads or changes anything.
"""

import json
import subprocess
import sys
from pathlib import Path, PurePosixPath

from claude_sessions.agents.local.fetch import fetch_json
from claude_sessions.models.pins.found import (
    CANT_CHECK_WORDS,
    CantCheck,
    Found,
    parts_of,
    projectors_of,
    require_gguf,
)

POINTER_FILE = ".lmstudio-home-pointer"
DEFAULT_FOLDER = ".lmstudio"
LMS_TIMEOUT_S = 10
ONE_PROJECTOR_WORDS = f"{CANT_CHECK_WORDS} Keep one projector file in this folder."
LOADED_UNCLEAR_WORDS = f"{CANT_CHECK_WORDS} Unload it in LM Studio and try again."
# What `lms ls --json` and /api/v0/models must agree on: (lms key path, API key).
AGREE = (
    (("publisher",), "publisher"),
    (("architecture",), "arch"),
    (("quantization", "name"), "quantization"),
    (("maxContextLength",), "max_context_length"),
    (("format",), "compatibility_type"),
)


def find(entry: dict) -> Found:
    """The files of the model LM Studio's API describes as `entry`.

    Raises:
        CantCheck: Anything is missing, doubled or different.
    """
    home = _lmstudio_folder()
    row = _only_row(_lms(home, "ls"), entry)
    models = _downloads_folder(home)
    relative = _relative(row.get("path"))
    main = models / relative
    require_gguf(main)
    files = parts_of(main)
    projectors = projectors_of(main.parent)
    if sum(file.stat().st_size for file in files + projectors) != row.get("sizeBytes"):
        raise CantCheck(ONE_PROJECTOR_WORDS if len(projectors) > 1 else CANT_CHECK_WORDS)
    if entry.get("state") == "loaded":
        _check_loaded(home, str(entry["id"]), row["path"])
    publisher = row["publisher"]
    if relative.parts[0] != publisher:
        raise CantCheck()
    names = tuple(file.relative_to(models).as_posix() for file in files + projectors)
    return Found("lm_studio", publisher, "gguf", models, names, path=relative.as_posix())


def entry_of(base_url: str, model_id: str) -> dict:
    """The model's /api/v0/models entry (LM Studio is running, since it answered)."""
    reply = fetch_json(base_url, "/api/v0/models") or {}
    listed = reply.get("data")
    rows = (
        [e for e in listed if isinstance(e, dict) and e.get("id") == model_id]
        if (isinstance(listed, list))
        else []
    )
    if len(rows) != 1:
        raise CantCheck()
    return rows[0]


def files_named(model_id: str) -> tuple[set[str], set[str]]:
    """The paths `lms` ties to this name, installed or loaded, and every model key those
    paths are listed under. A command that fails adds nothing.

    Raises:
        CantCheck: LM Studio's folder can't be told.
    """
    home = _lmstudio_folder()
    listed, loaded = _lms_or_nothing(home, "ls"), _lms_or_nothing(home, "ps")
    rows = [row for row in listed if row.get("modelKey") == model_id]
    rows += [row for row in loaded if row.get("identifier") == model_id]
    paths = {row["path"] for row in rows if isinstance(row.get("path"), str)}
    keys = {str(row.get("modelKey")) for row in listed if row.get("path") in paths}
    return paths, keys


def _home() -> Path:
    return Path.home()


def _lmstudio_folder() -> Path:
    try:
        pointed = (_home() / POINTER_FILE).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        pointed = ""
    except (OSError, ValueError) as error:
        raise CantCheck() from error
    return Path(pointed) if pointed else _home() / DEFAULT_FOLDER


def _command(folder: Path) -> list[str]:
    return [str(folder / "bin" / ("lms.exe" if sys.platform == "win32" else "lms"))]


def _lms(folder: Path, verb: str) -> list[dict]:
    try:
        done = subprocess.run(  # noqa: S603 (LM Studio's own program, fixed arguments)
            [*_command(folder), verb, "--json"],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=LMS_TIMEOUT_S,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        rows = json.loads(done.stdout.decode("utf-8"))
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError) as error:
        raise CantCheck() from error
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise CantCheck()
    return rows


def _lms_or_nothing(folder: Path, verb: str) -> list[dict]:
    try:
        return _lms(folder, verb)
    except CantCheck:
        return []


def _only_row(rows: list[dict], entry: dict) -> dict:
    """The one `lms ls` row for the API's model, agreeing with it and on this device."""
    found = [row for row in rows if row.get("modelKey") == entry.get("id")]
    if len(found) != 1:
        raise CantCheck()
    row = found[0]
    for keys, api_key in AGREE:
        value: object = row
        for key in keys:
            value = value.get(key) if isinstance(value, dict) else None
        if value is None or value != entry.get(api_key):
            raise CantCheck()
    # LM Link serves a model from another device: its file isn't the one here.
    if row.get("format") != "gguf" or row.get("deviceIdentifier") is not None:
        raise CantCheck()
    return row


def _downloads_folder(home: Path) -> Path:
    """Only this one key is kept: the file also holds access tokens."""
    try:
        folder = json.loads((home / "settings.json").read_bytes())["downloadsFolder"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        raise CantCheck() from error
    if not isinstance(folder, str) or not Path(folder).is_absolute():
        raise CantCheck()
    return Path(folder)


def _relative(path: object) -> PurePosixPath:
    """The row's path, which must stay inside the models folder."""
    if not isinstance(path, str) or "\\" in path or ":" in path:
        raise CantCheck()
    relative = PurePosixPath(path)
    if relative.is_absolute() or len(relative.parts) < 2 or ".." in relative.parts:
        raise CantCheck()
    return relative


def _check_loaded(home: Path, model_id: str, path: str) -> None:
    """`lms load --identifier` can give any file any id, so what's loaded must be this file.

    The field names of `lms ps --json` are unconfirmed: confirm them on the first real load.

    Raises:
        CantCheck: `lms ps` doesn't show this name exactly once, or shows another file.
    """
    rows = [row for row in _lms(home, "ps") if row.get("identifier") == model_id]
    if len(rows) != 1:
        raise CantCheck(LOADED_UNCLEAR_WORDS)
    if rows[0].get("path") != path:
        raise CantCheck()
