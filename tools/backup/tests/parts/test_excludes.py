"""What's left out, and that restic reads the list the way we do."""

import os
import random
from pathlib import Path

import pytest

from signal_backup.engine import snapshot_path
from signal_backup.parts import Excludes, escaped, part_patterns
from signal_backup.staging.walk import walk

CACHE_TAG = "Signature: 8a477f597d28d172789f06886806bc55\n"
# (path in the signal part, left out)
CASES = [
    ("life/analyses/x/models/m.bin", False),
    ("tools/audiohub/models/m.bin", True),
    ("renamed-env/lib/a.py", True),
    ("docs/~$a.docx", True),
    ("docs/a.docx", False),
    ("web/node_modules/p/i.js", True),
    (".git/config", True),
    (".claude/worktrees/w/.scratch/note", False),
    ("tools/x/.state/daemon.lock", True),
    ("tools/x/.state/state.json", False),
    ("tools/backup/.state/repo/config", True),
    ("tools/backup/.state/repo-old-1/config", True),
    ("tools/backup/.state/staging/manifest.json", False),
    ("cache/tagged/blob", True),
    ("money$.db", True),  # a staged database's live file
    ("money.db", False),
    ("repo/private-s-1a2b3c4d/notes", True),  # a private job's worktree
    ("repo/private-s-x-3fa9c1/notes", False),  # a manager that happens to be named so
]


def make_tree(root: Path) -> Excludes:
    for relative, _ in CASES:
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text("x", encoding="utf-8")
    (root / "renamed-env" / "pyvenv.cfg").write_text("home = x", encoding="utf-8")
    (root / "cache" / "tagged" / "CACHEDIR.TAG").write_text(CACHE_TAG, encoding="utf-8")
    excludes = Excludes(part_patterns("signal", root))
    excludes.add_path(root / "money$.db")
    walk(root, excludes)  # turns the marked folders into patterns
    return excludes


@pytest.mark.parametrize("relative, left_out", CASES)
def test_excludes(tmp_path, relative, left_out):
    excludes = make_tree(tmp_path)
    excludes.to_file(tmp_path / "list")

    assert Excludes.from_file(tmp_path / "list").rejects(tmp_path / relative) is left_out


@pytest.mark.parametrize(
    "name",
    [
        "two\nlines",
        "trailing ",
        pytest.param(
            "back\\slash",
            marks=pytest.mark.skipif(os.sep == "\\", reason="a separator on Windows"),
        ),
    ],
)
def test_a_path_that_would_read_as_another_is_not_a_pattern(tmp_path, name):
    excludes = Excludes()
    before = list(excludes.patterns)

    excludes.add_path(tmp_path / name)

    assert excludes.patterns == before


@pytest.mark.needs_restic
def test_restic_leaves_out_the_same_files(paths, restic, tmp_path):
    root = tmp_path / "tree"  # not the checkout: a made-up repo/ there would break the real one
    excludes = make_tree(root)
    listing = paths.home / "exclude.txt"
    excludes.to_file(listing)

    result = restic.backup([root], listing, "pc", 1)

    held = {entry.path for entry in restic.ls(result.snapshot_id) if entry.type == "file"}
    wrong = [name for name, out in CASES if (snapshot_path(root / name) in held) == out]
    assert not wrong and not result.missing


_FOLDERS = ("pkg", "node_modules", ".scratch", "[id]", "two words", "lib")
_NAMES = ("a.py", "shot.png", "[x].tsx", "run.log", "data.bin")


def _random_tree(root: Path, rng: random.Random) -> list[Path]:
    files = set()
    for _ in range(60):
        folders = [rng.choice(_FOLDERS) for _ in range(rng.randint(0, 3))]
        files.add(root.joinpath(*folders, rng.choice(_NAMES)))
    for file in files:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x", encoding="utf-8")
    return sorted(files)


def _random_rules(files: list[Path], root: Path, rng: random.Random) -> tuple[Excludes, list[Path]]:
    """Lines as a snapshot builds them, and the paths a `!` line names: the run hands restic
    those as roots of their own.
    """
    folders = sorted({step for file in files for step in file.parents if root in step.parents})
    copy = rng.choice(folders)
    first = [
        (os.path.join(escaped(copy), "*"), "worktrees"),
        ("!" + os.path.join(escaped(copy), ".scratch"), "worktrees"),
        (".scratch/**/*.png", "evidence"),
    ]
    # An early `!` below a folder that a later line drops.
    early = rng.sample(folders, 3)
    first += [(f"!{escaped(folder)}", "rebuilt") for folder in early]
    excludes = Excludes(first=first)
    for folder in [*rng.sample(folders, 2), early[0].parent]:
        if folder != root:
            excludes.add_path(folder)
    kept = rng.sample(files, 5) + rng.sample(folders, 3)
    for path in kept:
        excludes.keep_path(path)
    return excludes, [*early, *kept, copy / ".scratch"]


@pytest.mark.needs_restic
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_restic_and_our_matcher_agree(paths, restic, tmp_path, seed):
    rng = random.Random(seed)
    root = tmp_path / "tree"
    files = _random_tree(root, rng)
    excludes, named = _random_rules(files, root, rng)
    listing = paths.home / "exclude.txt"
    excludes.to_file(listing)

    result = restic.backup(list(dict.fromkeys([root, *named])), listing, "pc", 1)

    held = {entry.path for entry in restic.ls(result.snapshot_id) if entry.type == "file"}
    again = Excludes.from_file(listing)
    for file in files:
        saved = snapshot_path(file) in held
        assert saved != excludes.rejects(file), f"seed {seed}: {file.relative_to(root)}"
        assert saved != again.rejects(file), f"seed {seed}, read back: {file.relative_to(root)}"
