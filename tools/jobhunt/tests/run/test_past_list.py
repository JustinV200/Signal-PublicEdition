"""The past-list check, on real git repos: a list that is behind never starts a run."""

import subprocess

import pytest

from jobhunt_tool.run import past_list

HEADER = "date,company,title,location,url,ats,status,notes\n"
ACME = "2026-12-01,Acme,Eng,,https://x.example/1,,applied,\n"
BETA = "2026-12-02,Beta,Eng,,https://x.example/2,,applied,\n"


def _git(folder, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    done = subprocess.run(
        ["git", "-C", str(folder), *identity, *args], capture_output=True, text=True, check=True
    )
    return done.stdout


def _write(repo, rows):
    path = repo / past_list.LIST_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER + rows, encoding="utf-8")


def _repos(tmp_path, remote_rows):
    """A repo whose origin holds `remote_rows` (None: no list at all)."""
    origin, seed, repo = tmp_path / "origin.git", tmp_path / "seed", tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    (seed / "readme").write_text("x", encoding="utf-8")
    if remote_rows is not None:
        _write(seed, remote_rows)
    _git(seed, "add", "-A")
    _git(seed, "commit", "-qm", "seed")
    _git(seed, "push", "-q", str(origin), "main")
    subprocess.run(["git", "clone", "-q", str(origin), str(repo)], check=True)
    return repo


def _snapshot(repo):
    files = {p: p.read_bytes() for p in (repo / "life").rglob("*") if p.is_file()}
    return files, _git(repo, "status", "--porcelain")


@pytest.mark.parametrize(
    ("ours", "remote", "words"),
    [
        (ACME + BETA, ACME, None),  # rows only here are fine
        (ACME, ACME, None),
        ("", ACME + BETA, "2 jobs already applied to aren't"),
        (ACME, ACME + BETA, "1 job already applied to isn't in this PC's list"),
        (ACME.replace("applied", "partial"), ACME, "first: Acme"),
        (ACME.replace("https://x.example/1", "HTTPS://X.example/1 "), ACME, None),
        ("", None, None),
    ],
)
def test_a_list_behind_github_is_refused(tmp_path, ours, remote, words):
    repo = _repos(tmp_path, remote)
    _write(repo, ours)
    before = _snapshot(repo)

    got = past_list.past_list_words(repo, sleep=lambda _s: None)

    assert got is None if words is None else words in got
    assert _snapshot(repo) == before


@pytest.mark.parametrize(("failures", "refused"), [(2, False), (99, True)])
def test_a_failing_fetch_is_tried_again_then_refused(tmp_path, failures, refused):
    repo = _repos(tmp_path, ACME)
    fetches, pauses = [], []

    def run(argv, timeout_s):
        if "fetch" in argv:
            fetches.append(argv)
            if len(fetches) <= failures:
                return 128, "", "no route"
        return past_list.run_git(argv, timeout_s)

    got = past_list.past_list_words(repo, run, pauses.append)

    assert (got is not None) is refused
    assert len(fetches) == (5 if refused else failures + 1)
    assert pauses == [past_list.FETCH_PAUSE_S] * (len(fetches) - 1)


@pytest.mark.parametrize(
    ("old", "words"),
    [
        (ACME, None),
        (ACME + BETA, "1 job from the old PC isn't"),
        (None, "didn't arrive"),
    ],
)
def test_the_old_pcs_list_is_checked_after_a_move(tmp_path, old, words):
    repo = _repos(tmp_path, ACME)
    state = repo / "tools" / "fleet" / ".state"
    state.mkdir(parents=True)
    (state / "arrival.json").write_text('{"phase": "done"}', encoding="utf-8")
    if old is not None:
        (state / "old-applications.csv").write_text(HEADER + old, encoding="utf-8")

    got = past_list.past_list_words(repo, sleep=lambda _s: None)

    assert got is None if words is None else words in got


def test_a_status_changed_by_hand_since_the_move_still_counts(tmp_path):
    repo = _repos(tmp_path, "")
    _write(repo, ACME.replace("applied", "withdrawn"))
    state = repo / "tools" / "fleet" / ".state"
    state.mkdir(parents=True)
    (state / "arrival.json").write_text('{"phase": "done"}', encoding="utf-8")
    (state / "old-applications.csv").write_text(HEADER + ACME, encoding="utf-8")

    assert past_list.past_list_words(repo, sleep=lambda _s: None) is None


OWNER_HEADER = "date,company,title,location,source,status_seen\n"
GAMMA = "2026-12-03,Gamma,Eng,,inbox,\n"


@pytest.mark.parametrize(
    ("ours", "words"),
    [(GAMMA, None), ("", "1 job already applied to isn't in this PC's list (first: Gamma)")],
)
def test_what_the_owner_applied_to_by_hand_is_checked_too(tmp_path, ours, words):
    repo = _repos(tmp_path, ACME)
    seed = tmp_path / "seed"
    (seed / past_list.OWNER_REL).write_text(OWNER_HEADER + GAMMA, encoding="utf-8")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-qm", "owner")
    _git(seed, "push", "-q", str(tmp_path / "origin.git"), "main")
    (repo / past_list.OWNER_REL).write_text(OWNER_HEADER + ours, encoding="utf-8")

    got = past_list.past_list_words(repo, sleep=lambda _s: None)

    assert got is None if words is None else words in got
