"""What reaches the folder an agent reads: nothing excluded, nothing that isn't a plain file.

One dirty clone holds every hostile case. Real working-tree files go through build_filtered_tree;
entries Windows or a plain `git add` can't make (symlinks, a gitlink, clashing names) are added to
the resulting tree through a throwaway index.
"""

import os
import stat
import subprocess
from dataclasses import replace

import pytest
from fakes.wip_repos import make_clone, make_remote

from signal_rooms.code.ask.tree import select_files, write_tree
from signal_rooms.code.repos import RepoRules
from signal_rooms.code.snapshot import FilteredTree, build_filtered_tree

FILTERED_TEXT = "stored form\n"
SHARED = {
    "README.md": "hi\n",  # ordinary tracked file
    "app.py": "edited, not committed\n",
    "new.py": "untracked\n",
    "src/filtered.txt": FILTERED_TEXT,
    "log/app.log": "a repo's own log folder\n",  # room-folder names mean nothing here
    "room.json": "{}\n",
}
HIDDEN = [
    ".env",
    "private/notes.txt",
    "outside/x.py",
    "link_env",
    "link_drive",
    "sub_module",
    "CLAUDE.md",
    "sub/.claude/settings.json",
    ".MCP.json",
    "aux.txt",
    "clash.md",
    "Clash.md",
]


def _inject(clone, tree: str, index) -> str:
    """`tree` plus the entries that only an index can hold."""
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}

    def git(*args: str, data: str | None = None) -> str:
        done = subprocess.run(
            # protectNTFS off: git on Windows otherwise refuses to put aux.txt in an index.
            ["git", "-C", str(clone.path), "-c", "core.protectNTFS=false", *args],
            input=data,
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        return done.stdout.strip()

    def blob(text: str) -> str:
        return git("hash-object", "-w", "--stdin", data=text)

    git("read-tree", tree)
    # .env (base version) and outside/ are in the tree already; private/ is put back below.
    entries = [
        ("120000", blob(".env"), "link_env"),
        ("120000", blob("C:/"), "link_drive"),
        ("160000", clone.git("rev-parse", "HEAD"), "sub_module"),
        *(("100644", blob("x\n"), path) for path in (HIDDEN[1], *HIDDEN[6:])),
    ]
    for mode, oid, path in entries:
        git("update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}")
    return git("write-tree")


@pytest.fixture(scope="module")
def shared_folder(tmp_path_factory):
    """(the written folder, the smudge filter's marker file)."""
    root = tmp_path_factory.mktemp("tree")
    clone = make_clone(root, make_remote(root), "clone")
    marker = root / "smudge_ran"
    clone.git("config", "filter.mark.clean", "cat")
    clone.git("config", "filter.mark.smudge", f"echo x > '{marker.as_posix()}'; cat")
    (clone.path / "src").mkdir()
    (clone.path / ".gitattributes").write_bytes(b"src/filtered.txt filter=mark\n")
    (clone.path / "src" / "filtered.txt").write_bytes(FILTERED_TEXT.encode())
    for folder in ("private", "outside"):
        (clone.path / folder).mkdir()
    (clone.path / "private" / "notes.txt").write_bytes(b"mine\n")
    (clone.path / "outside" / "x.py").write_bytes(b"not in a shared folder\n")
    (clone.path / "log").mkdir()
    for name in ("log/app.log", "room.json"):
        (clone.path / name).write_bytes(SHARED[name].encode())
    clone.commit_all("tracked")
    (clone.path / "app.py").write_bytes(SHARED["app.py"].encode())
    (clone.path / "new.py").write_bytes(SHARED["new.py"].encode())
    (clone.path / ".env").write_bytes(b"NEW=2\n")
    rules = RepoRules(exclude=("private/",))
    tree = build_filtered_tree(replace(clone.repo, rules=rules))
    tree = replace(tree, tree=_inject(clone, tree.tree, root / "index"), branch="main")
    # The folder rule: everything but `outside/`.
    folders = tuple(
        name for name in (*SHARED, *HIDDEN, ".gitattributes") if not name.startswith("outside")
    )
    repo = replace(clone.repo, rules=replace(rules, folders=folders))
    dest = root / "out"
    files, left_out = select_files(repo, tree)
    assert left_out
    write_tree(clone.path, files, dest)
    return dest, marker


@pytest.mark.parametrize("path", HIDDEN)
def test_hidden_paths_are_absent(shared_folder, path):
    dest, _ = shared_folder
    names = [p.relative_to(dest).as_posix() for p in dest.rglob("*")]
    assert path not in names


def test_only_plain_read_only_files_with_stored_bytes(shared_folder):
    dest, marker = shared_folder
    files = {p.relative_to(dest).as_posix(): p for p in dest.rglob("*") if p.is_file()}
    assert set(files) == {*SHARED, ".gitattributes"}
    for name, text in SHARED.items():
        assert files[name].read_bytes().replace(b"\r\n", b"\n") == text.encode()
    assert not any(p.stat().st_mode & stat.S_IWUSR for p in files.values())
    assert not any(p.is_symlink() for p in dest.rglob("*"))
    assert not marker.exists(), "a smudge filter ran"


@pytest.mark.parametrize("case", ["--skip-worktree", "--assume-unchanged", "rm --cached"])
def test_paths_the_member_keeps_local_are_not_shared(tmp_path, case):
    """The WIP tree keeps the base version; the ask leaves the file out."""
    clone = make_clone(tmp_path, make_remote(tmp_path), "clone")
    if case == "rm --cached":
        clone.git("rm", "-q", "--cached", "app.py")
        (clone.path / ".gitignore").write_bytes(b"app.py\n")
    else:
        clone.git("update-index", case, "app.py")
    (clone.path / "app.py").write_bytes(b"LOCAL ONLY\n")
    tree = build_filtered_tree(clone.repo)
    assert clone.git("show", f"{tree.tree}:app.py") == clone.git("show", f"{tree.base}:app.py")
    files, left_out = select_files(clone.repo, tree)
    assert left_out
    assert "app.py" not in [item.path for item in files]


def test_a_file_named_like_a_folder_is_left_out(tmp_path):
    """Windows can't hold both "docs" and "Docs/": the file goes, whichever git lists first."""
    clone = make_clone(tmp_path, make_remote(tmp_path), "clone")

    def git(*args: str, data: str) -> str:
        command = ["git", "-C", str(clone.path), *args]
        # Bytes: text mode would turn "\n" into "\r\n" on Windows and into the names.
        done = subprocess.run(command, input=data.encode(), capture_output=True, check=True)
        return done.stdout.decode().strip()

    blob = git("hash-object", "-w", "--stdin", data="x\n")
    folder = git("mktree", data=f"100644 blob {blob}\ta.md\n")
    # git sorts capitals first: "Docs/" comes before "docs", "Lib" before "lib/".
    entries = [f"100644 blob {blob}\t{name}" for name in ("docs", "Lib")]
    entries += [f"040000 tree {folder}\t{name}" for name in ("Docs", "lib")]
    tree = git("mktree", data="\n".join(entries) + "\n")
    files, left_out = select_files(clone.repo, FilteredTree(tree, tree, "main"))
    assert left_out
    assert [item.path for item in files] == ["Docs/a.md", "lib/a.md"]
    write_tree(clone.path, files, tmp_path / "out")
