"""Executable classification (spec 7.9 Open rule)."""

import pytest

from signal_rooms.files import is_executable


@pytest.mark.parametrize(
    ("path", "flag", "expected"),
    [
        ("a.EXE", False, True),
        ("x.ps1", False, True),
        ("run.sh", False, True),
        ("b.desktop", False, True),
        ("c.lnk", False, True),
        ("d.jar", False, True),
        ("d.ahk", False, True),
        ("e.msi", False, True),
        ("doc.docm", False, True),
        ("tool.py", False, True),
        ("tool.pyw", False, True),
        ("mod.pyc", False, True),
        ("x.terminal", False, True),
        ("help.CHM", False, True),
        ("script", True, True),
        ("notes.txt", False, False),
        ("README.md", False, False),
        ("photo.exe.png", False, False),
        ("a.tar.gz", False, False),
    ],
)
def test_executable_table(path, flag, expected):
    assert is_executable(path, flag) is expected
