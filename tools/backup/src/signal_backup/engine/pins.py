"""The programs the backup downloads, pinned by version and hash.

restic's hashes are SHA-256, Proton's SHA-512, as each publishes them (Proton's in
https://proton.me/download/drive/cli/version.json). Change url and hash together.
"""

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Pin:
    """One download: where from, what it must hash to, and how to unpack it."""

    url: str
    digest: str
    algorithm: str
    packing: str  # "zip", "bz2" or "" for the program itself


_RESTIC = "https://github.com/restic/restic/releases/download/v0.20.0/restic_0.20.0_"
_PROTON = "https://proton.me/download/drive/cli/0.9.0/"
_WINDOWS = {
    "restic": Pin(
        _RESTIC + "windows_amd64.zip",
        "bba9061c3dce081701ab353ec8cb73a78be73b71a538aad560f2d1067602b7fe",
        "sha256",
        "zip",
    ),
    "proton-drive": Pin(
        _PROTON + "windows-x64/proton-drive.exe",
        "c68f2725b21bd8eddf83b816a059beeab4f1d2f0bb459e6bb53d1b1b972ea971"
        "e9d9f191d9cb2aa41f6560c04936aa60f28bb6382191cb0e4e51dd41d36c8bed",
        "sha512",
        "",
    ),
}
_LINUX = {
    "restic": Pin(
        _RESTIC + "linux_amd64.bz2",
        "0ccd9fa7885074a24603b051e01bf9bd8b5e45d6a1791e9d9887e9e9372107f7",
        "sha256",
        "bz2",
    ),
    "proton-drive": Pin(
        _PROTON + "linux-x64/proton-drive",
        "3533025ba69ae112b64e3e01fbcc1ad0688136a4043f6cf6a72886967d85fdcd"
        "9ec235479c2e113171614be5225bfba93427509a05ca5aa6071d924fa7e91ca8",
        "sha512",
        "",
    ),
}
PINS = _WINDOWS if sys.platform == "win32" else _LINUX
