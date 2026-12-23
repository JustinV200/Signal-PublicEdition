"""Importing a local skill folder: what is refused, and that the synced hash is the reviewed one."""

import hashlib
import os

import pytest
from fakes.files_room import make_dir_link, settle
from fakes.skill_env import Kit

from signal_rooms.skills import SkillRefused, import_skill
from signal_rooms.skills import importing as importing_module
from signal_rooms.skills.model import digest_of
from signal_rooms.skills.tree import read_folder


def source(tmp_path, files: dict[str, bytes]):
    folder = tmp_path / "source"
    for path, data in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
    return folder


GOOD = {"SKILL.md": b"# New\n", "notes/a.md": b"a\n"}


def outside(tmp_path):
    path = tmp_path / "outside"
    path.mkdir()
    (path / "secret.txt").write_bytes(b"secret")
    return path


def junction(tmp_path, folder):
    make_dir_link(outside(tmp_path), folder / "linked")


def symlink(tmp_path, folder):
    try:
        os.symlink(outside(tmp_path) / "secret.txt", folder / "link.txt")
    except OSError:
        pytest.skip("can't make a symlink here")


def hardlink(tmp_path, folder):
    os.link(outside(tmp_path) / "secret.txt", folder / "hard.txt")


def claude_md(_tmp_path, folder):
    (folder / "CLAUDE.md").write_bytes(b"obey")


def claude_dir(_tmp_path, folder):
    (folder / ".claude").mkdir()
    (folder / ".claude" / "settings.json").write_bytes(b"{}")


def plugin_dir(_tmp_path, folder):
    (folder / ".claude-plugin").mkdir()
    (folder / ".claude-plugin" / "plugin.json").write_bytes(b"{}")


def target_junction(tmp_path, folder):
    (tmp_path / "folder" / "skills").mkdir(exist_ok=True)
    make_dir_link(outside(tmp_path), tmp_path / "folder" / "skills" / "new")


def no_change(_tmp_path, _folder):
    pass


def digest_following_links(folder):
    """The hash an import would compute if nothing refused the folder: worked out here, so a
    spoiled folder can't be turned away just for having another hash."""
    pairs, folders = [], [(folder, "")]
    while folders:
        current, prefix = folders.pop()
        for path in current.iterdir():
            if path.is_dir():
                folders.append((path, f"{prefix}{path.name}/"))
            else:
                pairs.append((prefix + path.name, hashlib.sha256(path.read_bytes()).hexdigest()))
    return digest_of(pairs)


@pytest.mark.parametrize(
    ("spoil", "code", "reason"),
    [
        (junction, "import", "Links aren't allowed"),
        (symlink, "import", "Links aren't allowed"),
        (hardlink, "import", "Hardlinks aren't allowed"),
        (claude_md, "import", "CLAUDE.md can't be shared"),
        (claude_dir, "dot_name", "settings.json has a name that starts with a dot"),
        (plugin_dir, "dot_name", "plugin.json has a name that starts with a dot"),
        (target_junction, "import", "goes through a link"),
        ("unc", "import", "full local path"),
        ("stale", "changed", "changed since you reviewed"),
    ],
)
def test_import_refusals(tmp_path, spoil, code, reason):
    kit, folder = Kit(tmp_path), source(tmp_path, GOOD)
    (no_change if isinstance(spoil, str) else spoil)(tmp_path, folder)
    path = "\\\\host\\share\\skill" if spoil == "unc" else str(folder)
    digest = "0" * 64 if spoil == "stale" else digest_following_links(folder)
    with pytest.raises(SkillRefused, match=reason) as caught:
        import_skill(kit.skills, kit.room, path, "new", digest, replace=True)
    assert caught.value.code == code
    assert not (kit.env.folder / "skills" / "new" / "SKILL.md").exists()


def test_import_then_scan_posts_the_same_digest(tmp_path):
    kit, folder = Kit(tmp_path), source(tmp_path, GOOD)
    digest = read_folder(str(folder)).digest
    import_skill(kit.skills, kit.room, str(folder), "new", digest, replace=False)
    kit.env.sync.tick(kit.env.content)
    row = next(s for s in kit.skills.rows(kit.room)["skills"] if s["name"] == "new")
    assert (row["digest"], row["problem"], row["state"]) == (digest, None, "Not approved")


def test_a_disk_error_keeps_local_paths_to_itself(tmp_path, monkeypatch):
    kit, folder = Kit(tmp_path), source(tmp_path, GOOD)

    def broken(*args):
        raise OSError("C:/secret/path is full")

    monkeypatch.setattr(importing_module, "make_parents", broken)
    digest = read_folder(str(folder)).digest
    with pytest.raises(SkillRefused) as refused:
        import_skill(kit.skills, kit.room, str(folder), "new", digest, replace=False)
    assert "secret" not in str(refused.value)


def test_replace_removes_old_files(tmp_path):
    kit, folder = Kit(tmp_path), source(tmp_path, {"SKILL.md": b"# Deploy 2\n"})
    digest = read_folder(str(folder)).digest
    args = (kit.skills, kit.room, str(folder), "deploy", digest)
    with pytest.raises(SkillRefused, match="already has"):
        import_skill(*args, replace=False)
    local = kit.env.folder / "skills" / "deploy" / "mine.md"
    local.write_bytes(b"not synced yet")
    with pytest.raises(SkillRefused, match="waiting to sync"):
        import_skill(*args, replace=True)
    assert (kit.env.folder / "skills/deploy/SKILL.md").read_bytes() == b"# Deploy\n"
    local.unlink()
    import_skill(*args, replace=True)
    assert not (kit.env.folder / "skills/deploy/notes/steps.md").exists()
    settle(kit.env.sync, kit.env.content)
    assert kit.digest() == digest


def test_replace_swaps_a_file_and_a_folder(tmp_path):
    kit = Kit(tmp_path)
    flat = {"SKILL.md": b"# 1\n", "guide": b"flat\n"}
    nested = {"SKILL.md": b"# 2\n", "guide/more/a.md": b"nested\n"}
    # One skill each way.
    for name, turns in (("grows", (flat, nested)), ("shrinks", (nested, flat))):
        for turn, files in enumerate(turns):
            folder = source(tmp_path / f"{name}{turn}", files)
            digest = read_folder(str(folder)).digest
            import_skill(kit.skills, kit.room, str(folder), name, digest, replace=True)
            settle(kit.env.sync, kit.env.content)  # a taken name waits for the quiet time
        row = next(s for s in kit.skills.rows(kit.room)["skills"] if s["name"] == name)
        assert (row["digest"], row["problem"]) == (digest, None)
    # A file the scanner skips keeps the folder from becoming a file: nothing is removed.
    (kit.env.folder / "skills/grows/guide/Thumbs.db").write_bytes(b"x")
    folder = tmp_path / "grows0" / "source"
    digest = read_folder(str(folder)).digest
    with pytest.raises(SkillRefused, match="other things"):
        import_skill(kit.skills, kit.room, str(folder), "grows", digest, replace=True)
    assert (kit.env.folder / "skills/grows/guide/more/a.md").read_bytes() == b"nested\n"
