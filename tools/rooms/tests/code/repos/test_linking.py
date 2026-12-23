"""Linking a clone: id from the remote, credentials stripped, duplicates and bad rules refused."""

import shutil
import subprocess
from contextlib import nullcontext

import pytest

from signal_rooms.choices import Agreement
from signal_rooms.code.git import run_git
from signal_rooms.code.repos import (
    LinkTarget,
    RepoError,
    link_repo,
    load_links,
    remote_key,
    set_rules,
    unlink_repo,
)
from signal_rooms.code.repos.remote_url import repo_id

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
ROOM = "cd" * 32
URL = "https://user:tok@github.com/acme/repo.git"
AGREEMENT = Agreement("a" * 64, "b" * 64)


def _at(state_dir) -> LinkTarget:
    return LinkTarget(state_dir, ROOM, AGREEMENT)


def _clone(path, url=URL):
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if url:
        run_git(path, ["remote", "add", "origin", url])
    return path


def test_link_strips_credentials_and_id_follows_remote(tmp_path):
    repo = link_repo(_at(tmp_path), _clone(tmp_path / "a"), now=5)
    assert "tok" not in repo.remote
    assert repo.id == repo_id(remote_key(URL))
    assert load_links(tmp_path, ROOM) == [repo]
    assert "tok" not in (tmp_path / "rooms" / ROOM / "code_repos.json").read_text()


def test_duplicate_remote_and_missing_remote_refused(tmp_path):
    link_repo(_at(tmp_path), _clone(tmp_path / "a"))
    with pytest.raises(RepoError, match="already linked"):
        link_repo(_at(tmp_path), _clone(tmp_path / "b", "git@github.com:Acme/repo"))
    with pytest.raises(RepoError, match="no remote"):
        link_repo(_at(tmp_path), _clone(tmp_path / "c", None))


def test_link_is_refused_if_the_agreement_changed_while_git_ran(tmp_path):
    later = Agreement(AGREEMENT.membership, "c" * 64)
    with pytest.raises(RepoError, match="changed while linking"):
        link_repo(_at(tmp_path), _clone(tmp_path / "a"), hold=lambda: nullcontext(later))
    assert load_links(tmp_path, ROOM) == []


@pytest.mark.parametrize("name", ["--help", "-x", "a b", ""])
def test_bad_remote_name_refused(tmp_path, name):
    with pytest.raises(RepoError):
        link_repo(_at(tmp_path), _clone(tmp_path / "a"), remote_name=name)


def test_rules_unlink_and_corrupt_file(tmp_path):
    repo = link_repo(_at(tmp_path), _clone(tmp_path / "a"))
    with pytest.raises(RepoError):
        set_rules(_at(tmp_path), repo.id, {"exclude": ["!.env"]})
    with pytest.raises(RepoError):
        set_rules(_at(tmp_path), repo.id, {"nope": 1})
    changed = set_rules(_at(tmp_path), repo.id, {"shared": False, "folders": ["src/"]})
    assert changed.rules.folders == ("src",) and not changed.rules.shared
    unlink_repo(tmp_path, ROOM, repo.id)
    assert load_links(tmp_path, ROOM) == []
    (tmp_path / "rooms" / ROOM / "code_repos.json").write_text("{nope")
    with pytest.raises(RepoError):
        load_links(tmp_path, ROOM)
