"""The filtered tree keeps excluded and unshared paths at their base version (or drops them)."""

import os
import shutil

import pytest

from signal_rooms.code.snapshot import Skipped, SnapshotError, build_filtered_tree

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def _edit_app(c):
    c.write("app.py", "v2\n")


def _env_committed(c):
    c.write(".env", "NEW=2\n")
    c.commit_all()


def _env_local_committed(c):
    c.write(".env.local", "X=1\n")
    c.commit_all()


def _untracked(name):
    return lambda c: c.write(name, "secret\n")


def _settings(c):
    c.write("config/settings.json", '{"a": 1}\n')


def _src(c):
    c.write("src/x.py", "new\n")
    c.write("app.py", "v2\n")


def _ignored(c):
    c.write(".gitignore", "build/\n")
    c.write("build/out.log", "log\n")


def _tracked_but_ignored(c):
    c.write(".gitignore", "*.py\n")
    c.write("app.py", "v2\n")
    c.commit_all()


def _force_added(c):
    c.write(".gitignore", "*.log\n")
    c.write("kept.log", "forced\n")
    c.git("add", "-f", "kept.log")
    c.commit_all()


def _flagged_after_commit(c):
    c.write("app.py", "v2\n")
    c.commit_all()
    c.git("update-index", "--assume-unchanged", "app.py")
    c.write("app.py", "local only\n")


def _case_renamed_and_flagged(c):
    c.write("config.ini", "committed\n")
    c.commit_all()
    c.git("mv", "config.ini", "Config.ini")
    c.git("update-index", "--skip-worktree", "Config.ini")
    c.write("Config.ini", "local only\n")


def _delete(c):
    (c.path / "README.md").unlink()


def _symlink(c):
    try:
        os.symlink("../outside", c.path / "link")
    except (OSError, NotImplementedError):
        pytest.skip("can't make symlinks here")


def _hardlink(c):
    os.link(c.path / "app.py", c.path.parent / "outside_copy.py")
    c.write("app.py", "v2\n")  # same inode: the outside copy changes too


# (setup, rules, path, expected content or None when the path must be absent)
ROWS = {
    "committed .env goes back to base": (_env_committed, {}, ".env", "OLD=1\n"),
    "committed .env.local absent": (_env_local_committed, {}, ".env.local", None),
    "untracked secrets/token.txt": (_untracked("secrets/token.txt"), {}, "secrets/token.txt", None),
    "untracked id_rsa": (_untracked("id_rsa"), {}, "id_rsa", None),
    "KEY.PEM case": (_untracked("KEY.PEM"), {}, "KEY.PEM", None),
    "member exclude": (
        _settings,
        {"exclude": ("config/settings.json",)},
        "config/settings.json",
        "{}\n",
    ),
    "folder rule keeps app.py at base": (_src, {"folders": ("src",)}, "app.py", "v1\n"),
    "folder rule shares src": (_src, {"folders": ("src",)}, "src/x.py", "new\n"),
    "gitignored absent": (_ignored, {}, "build/out.log", None),
    "tracked edit shared": (_edit_app, {}, "app.py", "v2\n"),
    "committed edit, tracked and ignored": (_tracked_but_ignored, {}, "app.py", "v2\n"),
    "ignored file added with -f": (_force_added, {}, "kept.log", "forced\n"),
    "flagged file sends its commit": (_flagged_after_commit, {}, "app.py", "v2\n"),
    "flagged, renamed by case only": (_case_renamed_and_flagged, {}, "config.ini", "committed\n"),
    "deleted file absent": (_delete, {}, "README.md", None),
    "hardlinked file at base": (_hardlink, {}, "app.py", "v1\n"),
    "symlink absent": (_symlink, {}, "link", None),
}


@pytest.mark.parametrize("name", list(ROWS))
def test_excluded_and_unshared_paths_table(clone, name):
    setup, rules, path, expected = ROWS[name]
    setup(clone)
    result = build_filtered_tree(clone.linked(**rules))
    assert not isinstance(result, Skipped)
    listing = clone.git("ls-tree", "-r", "--name-only", result.tree).splitlines()
    if expected is None:
        assert path not in listing
    else:
        assert clone.git("show", f"{result.tree}:{path}") == expected.strip()


def test_ignore_stat_is_refused(clone):
    """With it git flags files assume-unchanged by itself, which would silently drop work."""
    clone.git("config", "core.ignoreStat", "true")
    with pytest.raises(SnapshotError, match="ignoreStat"):
        build_filtered_tree(clone.linked())
