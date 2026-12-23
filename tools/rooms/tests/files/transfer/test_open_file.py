"""Open and Show: what may not be opened, and the command each OS gets (nothing is launched)."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes.files_room import make_dir_link

from signal_rooms.files.transfer import open_file
from signal_rooms.files.transfer.open_file import OpenRefused, resolve_for_open

DATA = b"contents"


def _put(name, **kw):
    return lambda env: (env.put(name, DATA, **kw), name)[1]


def _edited_after_sync(env):
    env.put("a.txt", DATA)
    (env.folder / "a.txt").write_bytes(b"edited by me, longer")
    return "a.txt"


def _being_fetched(env):
    first = env.put("a.txt", DATA)
    env.post("a.txt", b"newer", (first.item,))  # the room moved on, our copy is the old one
    return "a.txt"


def _deleted(env):
    first = env.put("a.txt", DATA)
    env.tombstone("a.txt", (first.item,))
    return "a.txt"


def _link_in_path(env):
    env.put("d/a.txt", DATA)
    os.rename(env.folder / "d", env.folder / "moved")
    make_dir_link(env.folder / "moved", env.folder / "d")
    return "d/a.txt"


@pytest.mark.parametrize(
    ("setup", "words"),
    [
        (_put("tool.exe"), "executables"),
        (_put("Run.PS1"), "executables"),
        (_put("tool.pyw"), "executables"),
        (_put("run.txt", exec_flag=True), "executables"),
        (_edited_after_sync, "fully synced"),
        (_being_fetched, "fully synced"),
        (lambda env: (env.post("a.txt", DATA), "a.txt")[1], "isn't on this computer"),
        (_deleted, "isn't in this room"),
        (lambda env: "../x", "part"),
        (lambda env: "a.txt:stream", "illegal"),
        (lambda env: "tool.exe. ", "dot or space"),
        (_link_in_path, "link"),
        pytest.param(
            _put("report v1.0 final"),
            "executables",
            marks=pytest.mark.skipif(os.name != "nt", reason="a Windows launch rule"),
        ),
    ],
    ids="exe PS1 pyw flag edited fetch missing deleted out stream dots link spaced".split(),  # noqa: SIM905
)
def test_open_refusals(env, setup, words):
    rel = setup(env)
    with pytest.raises(OpenRefused, match=words):
        resolve_for_open(env.sync, env.content, rel, show=False)


@pytest.mark.parametrize(
    ("platform", "opened", "shown"),
    [
        ("win32", "{file}", '"/bin/explorer.exe" /select,"{file}"'),
        ("linux", ["/bin/xdg-open", "{file}"], ["/bin/xdg-open", "{folder}"]),
        ("darwin", ["/bin/open", "{file}"], ["/bin/open", "-R", "{file}"]),
    ],
)
def test_the_launch_command(env, monkeypatch, platform, opened, shown):
    env.put("my notes,v2.txt", DATA)
    env.put("tool.exe", DATA)
    path = resolve_for_open(env.sync, env.content, "my notes,v2.txt", show=False)
    assert path.is_absolute() and path.parent == env.folder.absolute()
    assert resolve_for_open(env.sync, env.content, "tool.exe", show=True)  # Show allows it
    calls: list = []
    monkeypatch.setattr(open_file, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(open_file, "program", lambda name: f"/bin/{name}")
    monkeypatch.setattr(open_file, "_spawn", calls.append)
    monkeypatch.setattr(os, "startfile", calls.append, raising=False)
    open_file.launch_open(path)
    open_file.launch_show(path)

    def filled(text):
        return text.format(file=path, folder=Path(path).parent)

    expected = [c if isinstance(c, list) else filled(c) for c in (opened, shown)]
    assert calls == [[filled(a) for a in c] if isinstance(c, list) else c for c in expected]
