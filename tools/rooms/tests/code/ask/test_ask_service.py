"""AskService: the answer comes back, the folder goes, and failures say only fixed words."""

import os
import shutil
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

import pytest

from signal_rooms.code.ask import AskError, job
from signal_rooms.code.ask.model import MAX_RAW_ANSWER_CHARS, Ask
from signal_rooms.code.repos import links, unlink_repo

ASK_ID = "1" * 32


def _offer(w, ask_id=ASK_ID):
    return w.service.offer(Ask(w.room, w.key["a"], ask_id, "what changed?", None, 0))


def _run(w):
    w.service.run_next(threading.Event())
    return w.service.result(w.room, w.key["a"], ASK_ID)


def test_answer_returns_and_the_folder_is_gone(world):
    w = world()
    w.clone.write("app.py", "EDITED")
    w.clone.write(".env", "SECRET=1\n")
    w.sessions.text = "done‮\x07"
    assert _offer(w) == "queued"
    assert _offer(w) == "queued"  # the same id again
    outcome = _run(w)
    assert (outcome.state, outcome.text) == ("done", "Some files aren't shared.\ndone")
    assert len(w.sessions.starts) == 1
    assert w.sessions.seen == [["README.md", "app.py"]]
    assert w.sessions.starts[0]["read_only"] is True
    assert list(w.temp.iterdir()) == []


@pytest.mark.parametrize(
    ("case", "error"),
    [("start fails", "their agent couldn't answer"), ("too slow", "it took too long")],
)
def test_failures_say_fixed_words_and_leave_nothing(world, case, error):
    w = world()
    if case == "start fails":
        w.sessions.start_error = AskError(f"boom at {w.clone.path}")
    else:
        w.sessions.state = "working"
        w.service.deps.limit_s = 0
    _offer(w)
    outcome = _run(w)
    assert (outcome.state, outcome.error, outcome.text) == ("failed", error, "")
    assert list(w.temp.iterdir()) == []


def test_an_exclude_added_while_writing_stops_the_job(world, monkeypatch):
    w = world()
    real = job.write_tree

    def write_then_exclude(*args):
        real(*args)
        w.rules(w.repo.id, {"exclude": ["app.py"]})

    monkeypatch.setattr(job, "write_tree", write_then_exclude)
    _offer(w)
    assert _run(w).state == "failed"
    assert not w.sessions.starts
    assert list(w.temp.iterdir()) == []


def test_the_answer_holds_no_path_to_the_folder(world, tmp_path, monkeypatch):
    w = world()
    # A home with a user name to find, and the temp folder inside it, as on Windows.
    home = tmp_path / "Users" / "Jane Doe"
    temp = home / "AppData" / "Temp"
    temp.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(tempfile, "tempdir", str(temp))

    def quoting(room, agent_id, turn_id):
        folder = Path(w.sessions.starts[0]["folder"])
        name, full = folder.parent.name, str(folder / "app.py")
        short = f"C:\\Users\\LONGNA~1\\Temp\\{name}\\tree\\app.py"
        forms = [full, Path(full).as_posix(), full.replace("\\", "\\\\"), full.upper()]
        forms += [Path(full).as_uri(), short]
        drive = home.drive.rstrip(":").lower()
        leaky = [
            full.replace("ask-", "ask\u200b-"),  # zero-width inside the folder's name
            str(temp),
            str(home),
            f"/{drive}{home.as_posix()[2:]}/x" if drive else str(home),
            f"{temp}{os.sep}SIGNAL~1{os.sep}tree{os.sep}app.py",
            full.replace("Jane Doe", "JANEDO~1"),
            f"{temp}{os.sep}\n{name}{os.sep}tree",  # wrapped before the name
            full.replace("ask-", "ask-\n"),  # wrapped inside it
            quote(full, safe=""),
            "Users\\Jane Doe\\x",  # no drive
            "\\\\localhost\\C$\\Users\\Jane Doe\\x",
            "C:\\Users\\\nJane Doe\\x",  # wrapped straight after Users
        ]
        text = "\n".join([f"see {form}" for form in forms] + leaky)
        return {"state": "done", "text": text, "error": None}

    w.sessions.request_result = quoting
    _offer(w)
    lines = _run(w).text.splitlines()[1:]
    assert [line.lower() for line in lines[:6]] == ["see app.py"] * 6
    assert "jane" not in "\n".join(lines).lower()


def test_an_absurdly_large_answer_is_refused(world):
    w = world()
    w.sessions.text = "x" * (MAX_RAW_ANSWER_CHARS + 1)
    _offer(w)
    assert _run(w).error == "their agent couldn't answer"


@pytest.mark.parametrize("change", ["exclude", "unshare", "unlink"])
def test_a_sharing_change_while_the_agent_runs_drops_the_answer(world, change):
    w = world()

    def change_then_answer(room, agent_id, turn_id):
        if change == "unlink":
            unlink_repo(w.state_dir, w.room, w.repo.id)
        else:
            rules = {"exclude": ["app.py"]} if change == "exclude" else {"shared": False}
            w.rules(w.repo.id, rules)
        return {"state": "done", "text": "app.py says", "error": None}

    w.sessions.request_result = change_then_answer
    _offer(w)
    outcome = _run(w)
    assert (outcome.state, outcome.text) == ("failed", "")


def test_a_repo_shared_under_an_old_agreement_is_not_answered_from(world):
    w = world()
    stored = links.load_links_file(w.state_dir, w.room)
    links.save_links(w.state_dir, w.room, links.LinksFile(stored.repos, "f" * 64))
    _offer(w)
    assert _run(w).error == "no shared repo here"
    assert not w.sessions.starts


def _rejoin(w):
    """The owner kicks b and lets b back in."""
    a, b = w.cluster["a"].signer, w.cluster["b"].signer
    w.cluster.log.kick(a, b)
    w.cluster.log.add(a, "reinstate", member=b.pub)
    w.cluster.log.add(b, "device_rebind", endpoint=b.node)
    for name in "abc":
        w.cluster.feed(name)
    w.cluster.settle()


@pytest.mark.parametrize("change", ["rejoin", "unshare", "exclude", "unlink", "relink"])
def test_a_kept_answer_is_dropped_for_good_once_its_code_may_not_leave(world, change):
    w = world()
    _offer(w)
    assert _run(w).state == "done"
    if change == "rejoin":
        _rejoin(w)
        w.rules(w.repo.id, {"shared": True})  # shared again, but under the new agreement
    elif change == "unlink":
        unlink_repo(w.state_dir, w.room, w.repo.id)
    elif change == "relink":  # another clone of the same remote, under the same repo id
        other = shutil.copytree(w.clone.path, w.clone.path.with_name("other-clone"))
        unlink_repo(w.state_dir, w.room, w.repo.id)
        w.link(w.room, other)
    else:
        w.rules(w.repo.id, {"exclude": ["app.py"]} if change == "exclude" else {"shared": False})

    def fetch():
        outcome = w.service.result(w.room, w.key["a"], ASK_ID)
        return outcome.state, outcome.text

    assert fetch() == ("failed", "")
    if change == "unlink":
        w.link(w.room, w.clone.path)
    elif change != "rejoin":
        w.rules(w.repo.id, {"shared": True, "exclude": []})
    assert fetch() == ("failed", "")
