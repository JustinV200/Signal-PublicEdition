"""The printed command that gets the old PC's work, for paths a shell would expand."""

import re
import shlex

from support.disk_pcs import commit, git, new_repo, put

from signal_fleet.move import Checkout
from signal_fleet.place.checkout import shell_quoted, where_work_is


def test_a_path_with_a_dollar_or_backtick_is_single_quoted():
    assert shell_quoted("/a b/c") == '"/a b/c"'
    assert shell_quoted("/a/$HOME") == "'/a/$HOME'"
    assert shell_quoted("/a/`x`") == "'/a/`x`'"
    assert shell_quoted("/a/o'$x") == '"/a/o\'$x"'


def test_the_command_single_quotes_such_paths_and_runs(tmp_path, monkeypatch):
    config = put(tmp_path / "gitconfig", "[user]\n\tname = t\n\temail = t@localhost\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = new_repo(tmp_path / "a $b `c")
    head = commit(repo, "one", **{"a.txt": "a\n"})
    wanted = Checkout(str(tmp_path / "w $x"), None, head, None, False)

    said = where_work_is(repo, wanted, "m1")

    command = re.search(r"`(git -C .* worktree add .*)`", said).group(1)
    assert f"-C '{repo}'" in command
    assert f"--detach '{wanted.path}-from-old-pc'" in command
    git(repo, *shlex.split(command)[3:])
    assert git(tmp_path / "w $x-from-old-pc", "rev-parse", "HEAD") == head
