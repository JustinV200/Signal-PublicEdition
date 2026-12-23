"""The tables: path translation, which config goes live, and the merged .env."""

import json

import pytest

from signal_fleet.move import Roots
from signal_fleet.place import (
    config_stays_behind,
    merge_env,
    path_pairs,
    project_folder,
    translate_json,
)

WIN = Roots("win32", r"C:\code\Signal", r"C:\Users\me", {})
LINUX = Roots("linux", "/home/me/code/Signal", "/home/me", {})
OTHER_HOME = Roots("linux", "/home/you/Signal", "/home/you", {})


@pytest.mark.parametrize(
    ("old", "new", "value", "expected", "leftover"),
    [
        (WIN, LINUX, r"C:\code\Signal\tools\x", "/home/me/code/Signal/tools/x", False),
        (WIN, LINUX, "c:/code/SIGNAL/Tools\\y", "/home/me/code/Signal/Tools/y", False),
        (WIN, LINUX, r"C:\code\other", "/home/me/code/other", False),
        (WIN, LINUX, r"C:\Users\me\.claude", "/home/me/.claude", False),
        (WIN, LINUX, r"C:\codeOther\a", r"C:\codeOther\a", True),
        (WIN, LINUX, r"D:\data", r"D:\data", True),
        (WIN, LINUX, "https://example.com/a", "https://example.com/a", False),
        (LINUX, WIN, "/home/me/code/Signal/tools/x", r"C:\code\Signal\tools\x", False),
        (LINUX, WIN, "/opt/elsewhere", "/opt/elsewhere", True),
        (LINUX, OTHER_HOME, "/home/me/.claude", "/home/you/.claude", False),
        (LINUX, OTHER_HOME, "/HOME/me/.claude", "/HOME/me/.claude", False),
    ],
)
def test_translate(old, new, value, expected, leftover):
    pairs = path_pairs(old, new)
    done = translate_json(
        json.dumps({"agents": [{"cwd": value}]}).encode(), pairs, old.platform, new.platform
    )
    assert json.loads(done.data)["agents"][0]["cwd"] == expected
    assert done.leftover == (("agents[0].cwd",) if leftover else ())
    # What was moved is looked for afterwards, under its key: a wrong case is then named.
    assert done.paths == ((("agents[0].cwd", expected),) if expected != value else ())


def test_translate_keys_without_quoting_them():
    pairs = path_pairs(WIN, LINUX)
    data = json.dumps({r"C:\code\Signal": {"root": r"E:\x"}}).encode()
    done = translate_json(data, pairs, "win32", "linux")
    assert list(json.loads(done.data)) == ["/home/me/code/Signal"]
    assert done.leftover == ("<a path>.root",)


@pytest.mark.parametrize(
    ("old", "new", "name", "expected"),
    [
        (WIN, LINUX, "C--code-Signal", "-home-me-code-Signal"),
        (WIN, LINUX, "c--code-signal-tools-x", "-home-me-code-Signal-tools-x"),
        (WIN, LINUX, "C--code-SignalX", "-home-me-code-SignalX"),
        (WIN, LINUX, "C--Users-me-notes", "-home-me-notes"),
        (WIN, LINUX, "D--data", "D--data"),
        (LINUX, WIN, "-home-me-code-Signal", "C--code-Signal"),
    ],
)
def test_project_folders(old, new, name, expected):
    assert project_folder(name, path_pairs(old, new)) == expected


CONFIG_ROWS = {
    "no path": (b'model = "a"', "toml", None, "win32", "linux", None),
    "drive": (b"dir = 'C:\\x'", "toml", None, "win32", "linux", "path"),
    "forward slashes": (b'dir = "C:/x"', "toml", None, "win32", "linux", "path"),
    "backslash, no drive": (b"dir = 'tools\\x'", "toml", None, "win32", "linux", "path"),
    "only in a comment": (b"a = 1  # C:\\x", "toml", None, "win32", "linux", None),
    "url": (b'url = "https://example.com"', "toml", None, "win32", "linux", None),
    "json without paths": (b'{"hour": 9}', "json", None, "win32", "linux", None),
    "path in a key": (b"[projects.'C:\\x']\na = 1", "toml", None, "win32", "linux", "path"),
    "own": (b"a = 1", "toml", b"a = 2", "win32", "linux", "own"),
    "own and a path": (b"d = 'C:\\x'", "toml", b"a = 2", "win32", "linux", "own"),
    "same bytes": (b"d = 'C:\\x'", "toml", b"d = 'C:\\x'", "win32", "linux", None),
    "same OS": (b"d = 'C:\\x'", "toml", None, "win32", "win32", None),
    "to Windows": (b'd = "/home/me/x"', "toml", None, "linux", "win32", "path"),
    "calibration": (b'{"corners": [1, 2]}', "json", None, "win32", "linux", None),
    "does not parse": (b"a = ", "toml", None, "win32", "linux", "path"),
}


@pytest.mark.parametrize("row", CONFIG_ROWS.values(), ids=CONFIG_ROWS)
def test_config_goes_live_or_stays(row):
    data, kind, own, old, new, expected = row
    assert config_stays_behind(data, kind, own, old, new) == expected


def test_env_merge():
    old = (
        b"KEY=old\r\nDIR=C:\\code\\Signal\\data # where\r\n# note\r\n"
        b'export Q="C:\\Users\\me\\a b"\r\nMULTI="one\r\ntwo"\r\nFAR=D:\\x\r\n'
    )
    own = b"KEY=new\r\nOWN=1\r\n"

    merged = merge_env(own, old, path_pairs(WIN, LINUX), "win32", "linux")

    assert merged.data == (
        b"KEY=new\nOWN=1\nDIR=/home/me/code/Signal/data # where\n"
        b'export Q="/home/me/a b"\nMULTI="one\ntwo"\nFAR=D:\\x\n'
    )
    assert (merged.added, merged.leftover) == (4, ("FAR",))


def test_env_merge_on_windows_leaves_a_complete_file_alone():
    own = b"A=1\r\n"
    assert merge_env(own, b"A=2\n", path_pairs(WIN, WIN), "win32", "win32").data == own
    added = merge_env(own, b"B=2\n", path_pairs(WIN, WIN), "win32", "win32")
    assert added.data == b"A=1\r\nB=2\r\n"
