"""The file trigger's path security table: only paths under the allowed roots once every
symlink is followed, and never a device, network or data-stream path."""

import os

import pytest

from signal_scheduler.triggers.world import WorldError
from signal_scheduler.triggers.world.kinds.files import watch_path

# (path relative to tmp_path, or absolute when it starts with "\\" or "//"; refusal words
#  or None when it's allowed)
CASES = {
    "inside-home": ("home/notes.txt", None),
    "relative": ("notes.txt", "full path"),
    "outside-every-root": ("other/notes.txt", "Only paths under"),
    "dot-dot-escape": ("home/../other/notes.txt", "Only paths under"),
    "symlink-escape": ("home/link/notes.txt", "Only paths under"),
    "device-name": ("home/NUL", "Device"),
    "device-name-with-extension": ("home/com1.txt", "Device"),
    "device-name-lowercase-extension": ("home/nul.txt", "Device"),
    "data-stream": ("home/notes.txt:hidden", "Device"),
    "unc-share": ("\\\\server\\share\\notes.txt", "Network"),
    "unc-mixed-slashes": ("/\\host\\share\\x", "Network"),
    "unc-mixed-slashes-2": ("\\/host/share/x", "Network"),
    "device-namespace": ("\\\\.\\PhysicalDrive0", "Network"),
}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_file_watch_paths(case, tmp_path) -> None:
    relative, refusal = case
    home = tmp_path / "home"
    (tmp_path / "other").mkdir()
    home.mkdir()
    if "link" in relative:
        _link(tmp_path / "other", home / "link")
    raw = relative
    if relative != "notes.txt" and not relative.startswith(("\\", "/\\")):
        raw = str(tmp_path / relative)
    if refusal is None:
        assert watch_path(raw, (home,)) == (home / "notes.txt").resolve()
        return
    with pytest.raises(WorldError, match=refusal):
        watch_path(raw, (home,))


def _link(target, link) -> None:
    """A directory symlink, or on Windows without the symlink right, a junction."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
