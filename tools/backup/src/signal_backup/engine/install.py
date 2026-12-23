"""Download a pinned program into .state/bin, and run nothing whose hash is wrong."""

import bz2
import hashlib
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Literal

from signal_backup import proc
from signal_backup.engine import pins
from signal_backup.errors import BackupError
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir

DOWNLOAD_TIMEOUT_S = 120.0  # for each read, not the whole download
VERSION_TIMEOUT_S = 120.0  # a first run can sit in a virus scan


def program_path(paths: BackupPaths, name: str) -> Path:
    """Where the program is installed."""
    return paths.bin_dir / (f"{name}.exe" if sys.platform == "win32" else name)


def install_engine(paths: BackupPaths, name: Literal["restic", "proton-drive"]) -> Path:
    """Install the pinned version of `name`, unless it's already there.

    Returns:
        The program.

    Raises:
        BackupError: The download failed, its hash is wrong or it doesn't run.
    """
    pin = pins.PINS[name]
    program = program_path(paths, name)
    marker = paths.bin_dir / f"{name}.sha"
    if program.is_file() and marker.is_file() and marker.read_text("ascii") == pin.digest:
        return program
    make_private_dir(paths.state_dir)
    download = paths.bin_dir / f"{name}.download"
    unpacked = paths.bin_dir / f"{name}.unpacked"
    try:
        paths.bin_dir.mkdir(exist_ok=True)
        _download(pin.url, download)
        _check_hash(download, pin, name)
        _unpack(download, pin.packing, unpacked)
        unpacked.chmod(0o755)
        os.replace(unpacked, program)
        done = proc.run_program([str(program), "version"], timeout_s=VERSION_TIMEOUT_S)
        if done.code != 0:
            raise BackupError(f"{name} was installed but doesn't run: {done.err.strip()[:200]}")
        marker.write_text(pin.digest, encoding="ascii")
    except (OSError, zipfile.BadZipFile) as error:
        raise BackupError(f"couldn't install {name}: {error}") from error
    finally:
        download.unlink(missing_ok=True)
        unpacked.unlink(missing_ok=True)
    return program


def _download(url: str, into: Path) -> None:
    request = urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S)
    with request as response, into.open("wb") as file:
        shutil.copyfileobj(response, file)


def _check_hash(file: Path, pin: pins.Pin, name: str) -> None:
    with file.open("rb") as handle:
        found = hashlib.file_digest(handle, pin.algorithm).hexdigest()
    if found != pin.digest:
        raise BackupError(f"the {name} download doesn't match its pinned hash; it was deleted")


def _unpack(download: Path, packing: str, into: Path) -> None:
    """Write the one program inside `download` to `into`; no name from the archive is used."""
    if packing == "zip":
        with zipfile.ZipFile(download) as archive:
            member = next((m for m in archive.namelist() if m.endswith(".exe")), None)
            if member is None:
                raise BackupError("the download holds no program")
            with archive.open(member) as source, into.open("wb") as target:
                shutil.copyfileobj(source, target)
    elif packing == "bz2":
        with bz2.open(download) as source, into.open("wb") as target:
            shutil.copyfileobj(source, target)
    else:
        os.replace(download, into)
