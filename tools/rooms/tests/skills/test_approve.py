"""Approving: what gets pinned and frozen, and what never does."""

from functools import partial
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.agreed_room import engine_for
from fakes.content_room import ContentRoom, pub
from fakes.rules_script import defaults
from fakes.skill_env import SKILL, STEPS, Kit

from signal_rooms.choices import OUT, agreed
from signal_rooms.choices.agreement import Agreement, agreement_of
from signal_rooms.files import FileSync, SyncState
from signal_rooms.skills import SkillRefused, prepare_run, service, views
from signal_rooms.store import load_room_settings
from signal_rooms.sync import admission_of
from signal_rooms.sync.rooms import RoomSet


def test_new_approval_drops_the_old_copy(tmp_path):
    kit = Kit(tmp_path)
    kit.approve()
    old = kit.frozen()
    kit.env.put(STEPS, b"edited\n", (kit.steps.item,))
    assert kit.skills.rows(kit.room)["skills"][0]["state"] == "Changed since you approved"
    kit.approve()
    assert kit.frozen() != old and prepare_run(kit.skills, kit.room, "deploy").how == "approved"
    kit.skills.unapprove(kit.room, "deploy")
    assert kit.refused() == "not_approved"
    assert not list(old.parent.glob("*.json"))


def test_auto_approve_leaves_no_pins(tmp_path):
    kit = Kit(tmp_path)
    kit.auto()
    kit.run()
    assert load_room_settings(kit.state_dir, kit.room).approved_skills == {}
    assert not (kit.state_dir / "rooms" / kit.room / "skills").exists()


def test_a_room_that_is_not_open_is_not_called_below_full_trust(tmp_path):
    kit = Kit(tmp_path)
    kit.env.content.can_post = lambda room_id, kind: False
    kit.agreement = None
    with pytest.raises(SkillRefused) as caught:
        kit.skills.rows(kit.room)
    assert caught.value.code == "not_ready"


def test_the_list_says_when_the_folder_is_missing(tmp_path):
    kit = Kit(tmp_path)
    kit.env.folder.rename(tmp_path / "moved")
    rooms = RoomSet(kit.state_dir, "ab" * 32)
    rooms.reload()
    kit.env.content.can_post = lambda room_id, kind: False
    kit.skills.agreed = partial(agreed, SimpleNamespace(rooms=rooms))
    kit.skills.folder_missing = rooms.folder_missing
    with pytest.raises(SkillRefused, match="folder is missing"):
        kit.skills.rows(kit.room)


def test_the_list_answers_while_the_file_lock_is_held(tmp_path, monkeypatch):
    kit = Kit(tmp_path)
    kit.env.put(SKILL, b"---\ndescription: Ships it\n---\n", (kit.skill.item,))
    digest = kit.digest()
    monkeypatch.setattr(service, "LIST_WAIT_S", 0.01)
    with monkeypatch.context() as held, kit.env.sync.lock:
        held.setattr(views, "read_snapshot", lambda *a: pytest.fail("opened a file unlocked"))
        (listed,) = kit.skills.rows(kit.room)["skills"]
    assert (listed["digest"], listed["description"]) == (digest, "")
    assert kit.skills.rows(kit.room)["skills"][0]["description"] == "Ships it"


def _engine(dag: ContentRoom, key: str, view=None):
    """A sync engine for the member `key`: every stored entry, replayed now unless `view`."""
    engine = engine_for(dag.log.verified(), key)
    if view is not None:
        engine.rooms["room"].view = view
    return engine


def _agreement(dag: ContentRoom, key: str, view=None) -> Agreement:
    return agreement_of(_engine(dag, key, view), "room")


def _voted_in(tmp_path):
    """A Kit approved as `us`, whom two concurrent member votes admitted."""
    kit, dag, us = Kit(tmp_path), ContentRoom(), pub(Ed25519PrivateKey.generate())
    dag.join(dag.a)
    dag.join(dag.b)
    fields = {"via": dag.code, **defaults("join_request", 1)}
    request = dag.log.add(us, "join_request", dag.head, **fields)
    first = dag.log.add(pub(dag.owner), "approve", request, request=request)
    for voter in (dag.a, dag.b):  # neither saw the other's vote
        dag.log.add(pub(voter), "approve", first, request=request)
    kit.agreement = _agreement(dag, us)
    kit.approve()
    return kit, dag, us, dag.view().head  # the vote that completed the join


def test_reordered_join_votes_keep_approvals(tmp_path):
    kit, dag, us, last_vote = _voted_in(tmp_path)
    before = dag.view().order
    # An owner entry on the vote that completed the join puts it first, so the other completes.
    dag.log.add(pub(dag.owner), "code_create", last_vote, **defaults("code_create", 1))
    after = dag.view().order
    assert after.index(last_vote) < after.index(before[-2])
    kit.agreement = _agreement(dag, us)
    assert kit.run().how == "approved"


def test_approvals_stay_off_once_we_leave(tmp_path):
    kit, dag, us, admitted_by = _voted_in(tmp_path)
    kit.auto()
    before, named = dag.view(), kit.agreement
    left = dag.log.add(us, "leave", admitted_by, last_aseq=None, last_item=None)
    # The stored leave renames the membership even for a view that never placed it.
    assert _agreement(dag, us, before) not in (OUT, named)
    # An owner entry on the leave re-orders the votes, which can drop the leave.
    dag.log.add(pub(dag.owner), "code_create", left, **defaults("code_create", 1))
    kit.agreement = _agreement(dag, us)
    assert kit.refused() == "not_approved"
    assert not kit.skills.rows(kit.room)["auto_approve"]


def test_a_refused_kick_changes_neither_approvals_nor_the_file_record(tmp_path):
    kit, dag, us, _ = _voted_in(tmp_path)
    state = SyncState(tmp_path / "record.json")
    folder = kit.env.folder
    named = [admission_of(_engine(dag, us), "room")]  # what the file record is tied to
    sync = FileSync(kit.room, folder, state, admission=lambda: named[0])
    sync.tick(kit.env.content)
    recorded = state.items()
    # A plain member may not kick: the log stores the entry and the rules refuse it.
    dag.log.add(pub(dag.a), "kick", dag.head, member=us, last_aseq=None, last_item=None)
    assert us in dag.view().current().members
    kit.agreement = _agreement(dag, us)
    named[0] = admission_of(_engine(dag, us), "room")
    assert kit.run().how == "approved"
    assert sync.tick(kit.env.content) == [] and state.items() == recorded
