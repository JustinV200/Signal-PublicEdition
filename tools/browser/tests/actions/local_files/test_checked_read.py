"""read_checked_file's path rules: which local files upload_file and read_download read.

Pure, on tmp_path. Folder links are junctions on Windows and symlinks elsewhere.
"""

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from support.local_files import no_disk

from browser_tool.actions import ActionError
from browser_tool.actions.local_files import read_checked_file

MAX_BYTES = 1024
IS_WINDOWS = sys.platform == "win32"
windows_only = pytest.mark.skipif(not IS_WINDOWS, reason="Windows path rules")
posix_only = pytest.mark.skipif(IS_WINDOWS, reason="Linux path rules")


def plain(root: Path) -> Path:
    """A small text file in the root."""
    path = root / "notes.txt"
    path.write_text("hello")
    return path


def named(*parts: str) -> Callable[[Path], Path]:
    """A small file at root/parts..., folders made as needed."""

    def make(root: Path) -> Path:
        path = root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
        return path

    return make


def link_folder(target: Path, link: Path) -> None:
    """A junction (Windows) or a symlink to the folder `target`."""
    if IS_WINDOWS:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def through_junction(root: Path) -> Path:
    """A file reached through a folder link inside the root that points inside it."""
    real = root / "real"
    real.mkdir()
    (real / "a.txt").write_text("x")
    link_folder(real, root / "jump")
    return root / "jump" / "a.txt"


def junction_to_outside(root: Path) -> Path:
    """A folder link inside the root to a folder outside it."""
    outside = root.parent / "outside"
    outside.mkdir()
    (outside / "a.txt").write_text("x")
    link_folder(outside, root / "out")
    return root / "out" / "a.txt"


def symlinked_file(root: Path) -> Path:
    """A symlink in the root to a file beside it."""
    (root / "link.txt").symlink_to(plain(root))
    return root / "link.txt"


def fifo(root: Path) -> Path:
    """A named pipe, which a plain open would wait on for ever."""
    os.mkfifo(root / "pipe")
    return root / "pipe"


def hard_link(root: Path) -> Path:
    """A second name for a file outside the root."""
    outside = root.parent / "secret.txt"
    outside.write_text("x")
    os.link(outside, root / "linked.txt")
    return root / "linked.txt"


def too_big(root: Path) -> Path:
    path = root / "big.bin"
    path.write_bytes(b"x" * (MAX_BYTES + 1))
    return path


ROWS = {
    "plain_file": (plain, None),
    "relative_path": (lambda root: Path("notes.txt"), "full path"),
    "missing": (lambda root: root / "nope.txt", "no such file"),
    "outside_the_roots": (lambda root: named("..", "elsewhere.txt")(root), "must come from"),
    "a_folder": (lambda root: root, "single name"),
    "junction_inside": (through_junction, "link, junction"),
    "junction_outside": (junction_to_outside, "link, junction"),
    "hard_link": (hard_link, "single name"),
    "dot_env": (named(".env"), "never read"),
    "dot_env_local": (named(".env.local"), "never read"),
    "dot_env_suffix": (named("prod.env"), "never read"),
    "browser_profile": (named(".profile-checker", "Cookies"), "never read"),
    "saved_cookies": (named(".State", "cookies.bin"), "never read"),
    "vault_folder": (named("Signal-Vault", "vault.bin"), "never read"),
    "pem_key": (named("server.PEM"), "never read"),
    "ssh_key": (named("id_ed25519"), "never read"),
    "over_the_cap": (too_big, "MB limit"),
}
POSIX_ROWS = {
    "symlinked_file": (symlinked_file, "link, junction"),
    "fifo": (fifo, "single name"),
    "lone_surrogate": (lambda root: f"{root}/\ud800", "no such file"),
    "root_in_another_case": (
        lambda root: str(plain(root)).replace("/life/", "/LIFE/"),
        "must come from",
    ),
}
# Refused before any filesystem call: a UNC path would open an SMB connection.
LEXICAL_ROWS = {
    "unc_share": (lambda root: r"\\attacker.example\share\notes.txt", "on a drive"),
    "forward_slash_unc": (lambda root: "//attacker.example/share/x.txt", "on a drive"),
    "verbatim_prefix": (lambda root: rf"\\?\{plain(root)}", "on a drive"),
    "device_namespace": (lambda root: r"\\.\PhysicalDrive0", "on a drive"),
    "drive_then_unc": (lambda root: r"C:\\attacker.example\share\x.txt", "on a drive"),
    "con_in_the_root": (lambda root: root / "CON", "Windows device"),
    "nul_with_extension": (lambda root: root / "nul.txt", "Windows device"),
    "com_with_trailing_dot": (lambda root: root / "com1 .log.", "Windows device"),
    "data_stream": (lambda root: Path(f"{plain(root)}:hidden"), "data stream"),
    "outside_the_roots_lexically": (lambda root: root / ".." / "x.txt", "must come from"),
}
POSIX_LEXICAL_ROWS = {
    "relative": (lambda root: "notes.txt", "full path"),
    "home_shorthand": (lambda root: "~/x", "full path"),
    "double_slash": (lambda root: "//host/x", "full path"),
    "drive_path": (lambda root: r"C:\x", "full path"),
    "nul_byte": (lambda root: f"{root}/notes\0.txt", "full path"),
    "dot_dot_out": (lambda root: f"{root}/../x.txt", "must come from"),
    "proc_self_root": (lambda root: f"/proc/self/root{root}/notes.txt", "must come from"),
}


def _check(tmp_path, make, refused):
    """Read the file `make` puts under a fresh root; expect its bytes or the refusal."""
    root = tmp_path / "life"
    root.mkdir()
    path = make(root)
    if refused is None:
        upload = read_checked_file(str(path), [root], MAX_BYTES)
        assert (upload.name, upload.data, upload.mime) == ("notes.txt", b"hello", "text/plain")
        return
    with pytest.raises(ActionError, match=refused) as refusal:
        read_checked_file(str(path), [root], MAX_BYTES)
    assert str(refusal.value).startswith("refused")


@pytest.mark.parametrize(("make", "refused"), ROWS.values(), ids=ROWS.keys())
def test_only_plain_files_under_the_roots_are_read(tmp_path, make, refused):
    _check(tmp_path, make, refused)


@posix_only
@pytest.mark.parametrize(("make", "refused"), POSIX_ROWS.values(), ids=POSIX_ROWS.keys())
def test_linux_links_pipes_and_letter_case(tmp_path, make, refused):
    _check(tmp_path, make, refused)


def _check_lexical(tmp_path, monkeypatch, make, refused):
    """Expect the refusal with every filesystem call turned into a failure."""
    root = tmp_path / "life"
    root.mkdir()
    path = make(root)

    with no_disk(monkeypatch), pytest.raises(ActionError, match=refused):
        read_checked_file(str(path), [root], MAX_BYTES)


@windows_only
@pytest.mark.parametrize(("make", "refused"), LEXICAL_ROWS.values(), ids=LEXICAL_ROWS.keys())
def test_network_device_and_outside_paths_are_refused_without_touching_disk(
    tmp_path, monkeypatch, make, refused
):
    _check_lexical(tmp_path, monkeypatch, make, refused)


@posix_only
@pytest.mark.parametrize(
    ("make", "refused"), POSIX_LEXICAL_ROWS.values(), ids=POSIX_LEXICAL_ROWS.keys()
)
def test_linux_paths_that_are_refused_without_touching_disk(tmp_path, monkeypatch, make, refused):
    _check_lexical(tmp_path, monkeypatch, make, refused)


def test_a_link_is_refused_before_anything_follows_it(tmp_path, monkeypatch):
    # resolve() would follow a link to a network share; the lstat walk must stop it first.
    root = tmp_path / "life"
    root.mkdir()
    path = junction_to_outside(root)

    def no_follow(*args, **kwargs):
        raise AssertionError("followed a link")

    monkeypatch.setattr(os.path, "realpath", no_follow)
    with pytest.raises(ActionError, match="link, junction"):
        read_checked_file(str(path), [root], MAX_BYTES)
