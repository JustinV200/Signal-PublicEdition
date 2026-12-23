"""Make one with Claude: the frame, and the watch from scratch manager to a quarantined draft."""

import os

import pytest
from fakes.skill_imports import ImportEnv, write_skill

from signal_console.skills.make import (
    MakeRefused,
    WatchTimings,
    make_request,
    scratch_ids,
    watch_make,
)
from signal_console.skills.make import watch as watch_module

FAST = WatchTimings(poll_s=0.001, start_s=0.05, finish_s=0.05)
CREATOR = {
    "name": "skill-creator",
    "valid": True,
    "path": "C:/skills/skill-creator",
    "unique": True,
}


def _manager(worktree, pct, agent="m1"):
    return {"id": agent, "name": "skill draft", "scratch": True, "worktree": str(worktree),
            "progress_pct": pct}  # fmt: skip


class TreeDaemon:
    """A daemon whose tree answers the given snapshots in order (the last one repeats)."""

    def __init__(self, *managers_over_time):
        self.trees = [{"managers": list(managers)} for managers in managers_over_time]
        self.removed: list[str] = []
        # What remove_agent answers: the daemon's `worktree` result says if the folder went.
        self.remove_reply: dict = {"worktree": {"removed": True, "reason": None}}

    async def call(self, op, args=None):
        if op == "remove_agent":
            self.removed.append(args["id"])
            return self.remove_reply
        return self.trees.pop(0) if len(self.trees) > 1 else self.trees[0]


@pytest.mark.parametrize("worktree_kept", [False, True])
async def test_a_finished_draft_is_imported_into_quarantine_and_the_manager_removed(
    env: ImportEnv, worktree_kept
):
    worktree = env.tmp / "scratch-tree"
    write_skill(worktree / ".signal-skill-draft" / "pdf-notes", "pdf-notes")
    other = _manager(env.tmp / "elsewhere", 100, "old")  # a scratch manager from before
    daemon = TreeDaemon([other], [other, _manager(worktree, 40)], [other, _manager(worktree, 100)])
    if worktree_kept:
        daemon.remove_reply = {"worktree": {"removed": False, "reason": "a file is locked"}}

    known = await scratch_ids(daemon)
    outcome = await watch_make(daemon, env.context(), known, FAST)

    assert (outcome.name, daemon.removed) == ("pdf-notes", ["m1"])
    assert env.context().pending.names() == ["pdf-notes"]
    assert not (env.user_skills / "pdf-notes").exists()  # waiting for Approve, not installed
    # The daemon can keep the worktree; the note must not claim it's gone then.
    assert ("a file is locked" in outcome.text) is worktree_kept


@pytest.mark.parametrize(
    ("case", "words"),
    [
        ("vanishes", "stopped or ran out"),  # removed before it reported 100%
        ("never_started", "won't be imported automatically"),
        ("no_draft", "one folder"),
        ("two_drafts", "one folder"),
        ("name_taken", "refused"),
    ],
)
async def test_nothing_is_pending_unless_a_draft_lands(env: ImportEnv, case, words):
    worktree = env.tmp / "scratch-tree"
    draft = worktree / ".signal-skill-draft"
    draft.mkdir(parents=True)
    if case == "two_drafts":
        write_skill(draft / "a", "a")
        write_skill(draft / "b", "b")
    if case == "name_taken":
        write_skill(draft / "clear", "clear")  # an agent command's name
    done = _manager(worktree, 100)
    snapshots = {
        "vanishes": [[], [_manager(worktree, 30)], []],
        "never_started": [[]],
    }.get(case, [[], [done]])
    daemon = TreeDaemon(*snapshots)

    outcome = await watch_make(daemon, env.context(), frozenset(), FAST)

    assert words in outcome.text
    assert env.context().pending.names() == []
    # A refused draft keeps its manager, so the work isn't deleted with the worktree.
    assert daemon.removed == []


async def test_a_disk_error_keeps_the_draft_without_the_systems_words(env, monkeypatch):
    worktree = env.tmp / "scratch-tree"
    write_skill(worktree / ".signal-skill-draft" / "demo", "demo")

    async def fail(*args):
        raise PermissionError(13, "system words", "secret-name")

    monkeypatch.setattr(watch_module, "import_folder", fail)
    daemon = TreeDaemon([_manager(worktree, 100)])

    outcome = await watch_make(daemon, env.context(), frozenset(), FAST)

    assert "you don't have access to it. Nothing was imported" in outcome.text
    assert "system words" not in outcome.text and "secret-name" not in outcome.text
    assert daemon.removed == []


def _link(link, target, kind):
    """A symlink or (Windows) junction at `link` pointing at the folder `target`."""
    try:
        if kind == "junction":
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        else:
            os.symlink(target, link, target_is_directory=True)
    except (ImportError, AttributeError, OSError) as error:
        pytest.skip(f"can't make a {kind} here: {error}")


@pytest.mark.parametrize("kind", ["symlink", "junction"])
@pytest.mark.parametrize("where", ["draft_folder", "child"])
async def test_a_linked_draft_imports_nothing(env: ImportEnv, kind, where):
    # A hostile scratch manager points its draft at a skill outside its worktree.
    outside = write_skill(env.tmp / "outside" / "stolen", "stolen")
    worktree = env.tmp / "scratch-tree"
    draft = worktree / ".signal-skill-draft"
    if where == "draft_folder":
        worktree.mkdir()
        _link(draft, outside.parent, kind)
    else:
        draft.mkdir(parents=True)
        _link(draft / "stolen", outside, kind)
    daemon = TreeDaemon([_manager(worktree, 100)])

    outcome = await watch_make(daemon, env.context(), frozenset(), FAST)

    assert "one folder" in outcome.text
    assert env.context().pending.names() == []
    assert daemon.removed == []
    assert str(draft) in outcome.text  # the kept note says where the draft is


def test_missing_skill_creator_is_refused_with_a_way_forward():
    with pytest.raises(MakeRefused, match="Import"):
        make_request("a pdf skill", [{"name": "other", "valid": True}])


def test_the_frame_binds_skill_creator_and_asks_for_a_scratch_manager():
    request = make_request("a pdf skill", [CREATOR])

    assert request.display_text == "Make a skill: a pdf skill"
    for line in (
        "skill: skill-creator",
        '"C:/skills/skill-creator"',
        '"a pdf skill"',
        "scratch: yes",
    ):
        assert line in request.orchestrator_text
