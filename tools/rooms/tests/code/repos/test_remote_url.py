"""Remote URLs: one key per repo across URL forms, credentials stripped, helpers refused."""

import pytest

from signal_rooms.code.repos import RepoError, remote_key, strip_credentials
from signal_rooms.code.repos.remote_url import repo_id

SAME = [
    "https://github.com/Acme/Repo.git",
    "git@github.com:acme/repo.git",
    "ssh://git@github.com:2222/acme/repo",
    "https://user:tok@GitHub.com/acme/repo/",
    "git://github.com/acme/repo.git",
]
DIFFERENT = ["https://github.com/acme/other", "https://gitlab.com/acme/repo"]


def test_same_repo_matches():
    assert len({remote_key(url) for url in SAME}) == 1
    assert len({remote_key(SAME[0]), *map(remote_key, DIFFERENT)}) == 3
    assert remote_key("C:\\x\\r.git") == remote_key("C:/x/r") == remote_key("file:///C:/x/r")
    assert repo_id(remote_key(SAME[0])) == repo_id(remote_key(SAME[1]))


@pytest.mark.parametrize(
    "url",
    [
        "",
        "ext::sh -c x",
        "fd::3",
        "gopher://h/x",
        "https://h/x\n",
        "x" * 3000,
        "user:tok@h:x/y",
        "https://[h/x",
    ],
)
def test_bad_remotes_refused(url):
    with pytest.raises(RepoError):
        remote_key(url)


def test_credentials_never_kept():
    assert "tok" not in strip_credentials("https://user:tok@h/x")
    assert strip_credentials("https://h/x?access_token=tok#tok") == "https://h/x"
    assert strip_credentials("git@h:x/y") == "git@h:x/y"
