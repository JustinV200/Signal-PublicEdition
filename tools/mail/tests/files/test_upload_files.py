"""Attachment path security: only plain, direct paths to non-secret regular files in the roots.

The on-disk table runs the rows of the OS it runs on (junctions on Windows, symlinks on
POSIX). The POSIX path-shape rows also run on Windows, since they refuse before any disk access.
"""

import os
from pathlib import Path

import pytest

from mail_tool.config import UploadSettings
from mail_tool.errors import FileRefused
from mail_tool.files import read_attachments, read_checked_file

IS_WINDOWS = os.name == "nt"

# 2 KB in all, so "big.bin" (3 KB) and two 1.5 KB files are over it.
MAX_MB = 2 / 1024


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A life/ root with a good file, secret-ish files, a junction and a hard link."""
    life = tmp_path / "life"
    files = {
        "ok.pdf": b"%PDF-1.7",
        "half1.txt": b"a" * 1500,
        "half2.txt": b"b" * 1500,
        "big.bin": b"x" * 3000,
        ".env": b"SECRET=1",
        ".env.local": b"SECRET=1",
        "prod.env": b"SECRET=1",
        "id_rsa": b"key",
        "server.KEY": b"key",
        ".state/cookies.txt": b"c",
        ".profile-edge/x.txt": b"p",
        "my-vault/x.txt": b"v",
        "real/x.txt": b"r",
        "linked.txt": b"l",
        "client_secret_123.json": b"{}",
        "token.json": b"{}",
        ".git-credentials": b"c",
        ".ssh/config": b"s",
        ".aws/credentials": b"a",
    }
    for name, data in files.items():
        (life / name).parent.mkdir(parents=True, exist_ok=True)
        (life / name).write_bytes(data)
    (tmp_path / "outside.txt").write_bytes(b"o")
    if IS_WINDOWS:
        import _winapi

        _winapi.CreateJunction(str(life / "real"), str(life / "junction"))
    else:
        (life / "junction").symlink_to(life / "real", target_is_directory=True)
        (life / "escape").symlink_to(tmp_path, target_is_directory=True)
        (life / "linkfile.txt").symlink_to(life / "ok.pdf")
    os.link(life / "linked.txt", life / "linked-again.txt")
    return life


WINDOWS_ONLY_ROWS = [
    (["\\\\server\\share\\ok.pdf"], "full path"),
    (["\\\\?\\{root}\\ok.pdf"], "full path"),
    (["\\\\.\\{root}\\ok.pdf"], "full path"),
    (["{root}/nul.txt"], "device"),
    (["{root}/CON .log"], "device"),
    (["{root}/ok.pdf:hidden"], "device"),
    (["{root}/conin$"], "device"),
    (["{root}/../outside.txt"], "must come from"),
]
POSIX_ONLY_ROWS = [
    (["{root}/../outside.txt"], "full path"),
    (["{root}/escape/outside.txt"], "link, junction"),
    (["{root}/linkfile.txt"], "link, junction"),
    (["{root}/nul.txt"], "no such file"),  # a legal name on POSIX, just absent
]


@pytest.mark.parametrize(
    ("paths", "reason"),
    [
        (["{root}/ok.pdf", "{root}/half1.txt"], None),
        (["life/ok.pdf"], "full path"),
        (["{root}/junction/x.txt"], "link, junction"),
        (["{root}/missing.pdf"], "no such file"),
        (["{root}/.env"], "never attached"),
        (["{root}/.env.local"], "never attached"),
        (["{root}/prod.env"], "never attached"),
        (["{root}/id_rsa"], "never attached"),
        (["{root}/server.KEY"], "never attached"),
        (["{root}/.state/cookies.txt"], "never attached"),
        (["{root}/.profile-edge/x.txt"], "never attached"),
        (["{root}/my-vault/x.txt"], "never attached"),
        (["{root}/client_secret_123.json"], "never attached"),
        (["{root}/token.json"], "never attached"),
        (["{root}/.git-credentials"], "never attached"),
        (["{root}/.ssh/config"], "never attached"),
        (["{root}/.aws/credentials"], "never attached"),
        (["{root}/linked.txt"], "single name"),
        (["{root}/big.bin"], "over the"),
        (["{root}/half1.txt", "{root}/half2.txt"], "over the"),
        *(WINDOWS_ONLY_ROWS if IS_WINDOWS else POSIX_ONLY_ROWS),
    ],
)
def test_only_direct_non_secret_files_inside_the_roots_are_read(
    root: Path, paths: list[str], reason: str | None
) -> None:
    settings = UploadSettings(roots=(str(root),), max_mb=MAX_MB)
    given = [path.format(root=root) for path in paths]

    if reason is None:
        files = read_attachments(given, settings)
        assert [(file.name, file.mime) for file in files] == [
            ("ok.pdf", "application/pdf"),
            ("half1.txt", "text/plain"),
        ]
        assert files[0].data == b"%PDF-1.7"
    else:
        with pytest.raises(FileRefused, match=reason):
            read_attachments(given, settings)


@pytest.mark.parametrize(
    "path",
    ["relative/ok.pdf", "~/ok.pdf", "./ok.pdf", "//server/share/ok.pdf", "/ok/../../etc/passwd",
     "/ok\0.pdf", "C:/ok.pdf"],
)  # fmt: skip
def test_posix_path_shape_is_checked_before_any_disk_access(path: str) -> None:
    with pytest.raises(FileRefused, match="starting with /"):
        read_checked_file(path, [Path("/ok")], 1024, windows=False)
