"""What goes into a listing and onto the going list."""

import os

import pytest
from support.disk_pcs import MIGRATION, commit, git, new_repo, pcs, put  # noqa: F401

from signal_fleet.errors import Refused
from signal_fleet.payload import KeyforgeDirs, collect, going, read_sources, roots_of


def link_to(link, target):
    target.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link)


def listed(old):
    listing = collect(old.paths, old.sources(), None, MIGRATION)
    return listing, {(entry.part, entry.rel) for entry in listing.entries}


def test_collect_leaves_out(pcs):  # noqa: F811
    old, _ = pcs
    left = [
        "tools/x/node_modules/a.js",
        "tools/x/__pycache__/a.pyc",
        "tools/x/.state/renamed-env/pyvenv.cfg",
        "tools/x/.state/renamed-env/lib/a.py",
        "tools/x/.state/cache/CACHEDIR.TAG",
        "tools/x/.state/a.db-shm",
        "tools/rooms/.state/daemon.lock",
        "tools/browser/.profile/Cookies",
        "tools/browser/.state/cookies.bin",
        "tools/mail/.state/accounts/me.bin",
        "tools/jobhunt/.state/accounts.json",
        "tools/jobhunt/.state/runner.json",
        "tools/rooms/.state/identity.json",
        "tools/rooms/.state/rooms/r1/recovery-codes/a.json",
        "tools/sessions/.state/token",
        "tools/fleet/.state/away.json",
    ]
    kept = [".scratch/uv.lock", "tools/x/.state/a.db", "tools/mail/.state/google_client.json"]
    for rel in left + kept:
        put(old.root / rel, "x")
    put(old.home / ".claude" / ".credentials.json", "x")
    link_to(old.root / "tools" / "x" / ".state" / "shortcut", old.parent / "elsewhere")

    listing, entries = listed(old)

    signal = {rel for part, rel in entries if part == "signal"}
    assert signal == set(kept)
    assert not any(part == "claude" for part, _ in entries)
    assert any(n.id == "link:signal/tools/x/.state/shortcut" for n in listing.notes)


def test_extra_path_around_signal_keeps_secrets_behind(pcs):  # noqa: F811
    old, _ = pcs
    put(old.root / "tools" / "rooms" / ".state" / "identity.json", "sealed")
    put(old.home / "vault" / "store.json", "sealed")
    put(old.parent / "notes.txt", "n")
    old.extras = [old.parent, old.home]

    _, entries = listed(old)

    names = {rel.split("/")[-1] for _, rel in entries}
    assert "notes.txt" in names
    assert not names & {"identity.json", "store.json"}


def test_git_work_is_not_sent_as_files(pcs):  # noqa: F811
    old, _ = pcs
    other = new_repo(old.parent / "tool")
    commit(other, "one", **{".gitignore": "secret.txt\n", "a.txt": "a"})
    put(other / "new.txt", "new")
    put(other / "secret.txt", "s")
    put(old.root / "untracked.txt", "u")
    old.gits = [other]
    old.extras = [other]

    listing, entries = listed(old)

    assert {rel for part, rel in entries if part == "extra:1"} == {"secret.txt"}
    assert ("signal", "untracked.txt") not in entries
    assert [repo.part for repo in listing.repos] == ["signal", "git:tool"]


def test_going_list_names_every_top_folder(pcs):  # noqa: F811
    old, _ = pcs
    other = new_repo(old.parent / "tool")
    commit(other, "one", **{".gitignore": "big.bin\n", "a.txt": "a"})
    put(other / "big.bin", "x" * 100)
    git(old.root, "worktree", "add", "-q", str(old.parent / "trees" / "w1"), "-b", "w1")
    put(old.parent / "stuff" / "a", "abc")
    put(old.parent / "loose.txt", "abcd")
    put(old.parent / "wanted" / "a", "ab")
    put(old.root / "tools" / "audiohub" / "models" / "m.bin", "12345")
    old.gits, old.extras = [other], [old.parent / "wanted"]

    rows = {row.name: row for row in going(old.paths, old.sources(), None)}

    assert {path.name for path in old.parent.iterdir()} <= set(rows)
    assert [rows[name].status for name in ("Signal", "tool", "trees", "stuff", "wanted")] == [
        "whole",
        "git",
        "git",
        "no",
        "whole",
    ]
    assert rows["tool"].bytes == 100
    assert (rows["stuff"].bytes, rows["loose.txt"].bytes) == (3, 4)
    assert rows["Signal: downloaded models"].bytes == 5
    listing, _ = listed(old)
    notes = {note.id for note in listing.notes}
    assert {"not-going:stuff", "not-going:loose.txt", "not-going:tool"} <= notes


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"v": 2, "platform": "x", "pc_id": "p", "parts": [], "reenter": []}',
        '{"v": 1, "platform": "x", "pc_id": "p", "reenter": []}',
        '{"v": 1, "platform": "x", "pc_id": "p", "reenter": [], "parts": []}',
        '{"v": 1, "platform": "x", "pc_id": "p", "reenter": [], "parts": [{"id": "signal"}]}',
    ],
)
def test_another_shape_of_sources_is_refused(text):
    with pytest.raises(Refused):
        read_sources(text)


def test_keyforge_folders_are_known_before_they_exist(pcs):  # noqa: F811
    old, _ = pcs
    dirs = KeyforgeDirs(str(old.parent / "model"), str(old.parent / "users"))

    roots = roots_of(old.paths, old.sources(), dirs)

    assert roots.parts["keyforge:model"] == dirs.model
    listing = collect(old.paths, old.sources(), dirs, MIGRATION)
    assert not [e for e in listing.entries if e.part.startswith("keyforge")]
    assert not [n for n in listing.notes if n.id.startswith("unreadable")]
