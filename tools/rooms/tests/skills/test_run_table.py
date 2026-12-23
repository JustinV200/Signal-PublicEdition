"""What may run: the security table for approvals, frozen copies and auto-approve."""

import threading
from dataclasses import replace

import pytest
from fakes.files_room import make_dir_link
from fakes.skill_env import STEPS, Kit, texts

from signal_rooms.choices import OUT, Agreement
from signal_rooms.skills import SkillRefused
from signal_rooms.skills.service import CHANGE_LOCK
from signal_rooms.store import load_room_settings, update_room_settings

APPROVED = {"SKILL.md": "# Deploy\n", "notes/steps.md": "step one\n"}


def never_approved(k):
    assert k.refused() == "not_approved"


def approved_unchanged(k):
    k.approve()
    run = k.run()
    assert (run.how, texts(run)) == ("approved", APPROVED)
    assert not k.frozen().is_relative_to(k.env.folder)


def changed_by(change):
    def case(k):
        k.approve()
        change(k)
        assert k.refused() == "changed"

    return case


def live_edit_before_scan(k):
    k.approve()
    (k.env.folder / STEPS).write_bytes(b"do something else\n")
    assert texts(k.run()) == APPROVED


def damaged_by(damage):
    def case(k):
        k.approve()
        damage(k.frozen())
        assert k.refused() == "damaged"

    return case


def swapped_copy(k):
    k.approve()
    path = k.frozen()
    k.env.put("skills/other/SKILL.md", b"# Other\n")
    other = next(s for s in k.skills.rows(k.room)["skills"] if s["name"] == "other")
    k.skills.approve(k.room, "other", other["digest"])
    [theirs] = (path.parent.parent / "other").glob("*.json")
    path.write_bytes(theirs.read_bytes())
    assert k.refused() == "damaged"


def stale_review(k):
    seen = k.skills.review(k.room, "deploy")["digest"]
    k.env.post(STEPS, b"new\n", (k.steps.item,))
    with pytest.raises(SkillRefused, match="changed"):
        k.skills.approve(k.room, "deploy", seen)
    assert load_room_settings(k.state_dir, k.room).approved_skills == {}


def auto_without_pin(k):
    k.auto()
    run = k.run()
    assert (run.how, texts(run), run.digest) == ("auto", APPROVED, k.digest())


def auto_off_again(k):
    k.auto()
    k.auto(False)
    assert k.refused() == "not_approved"
    k.approve()
    k.auto()
    k.auto(False)
    assert k.run().how == "approved"


def auto_missing_bytes(k):
    k.auto()
    k.env.post(STEPS, b"not here yet\n", (k.steps.item,))
    assert k.refused() == "not_synced"


def auto_conflict(k):
    k.auto()
    k.env.post(STEPS, b"theirs\n")
    assert k.refused() == "conflict"


def mode_lowered(k):
    k.approve()
    k.env.content.room.set_mode("read_only_agent")
    assert k.refused() == "mode"


def not_opted_in(k):
    k.approve()
    k.env.content.can_post = lambda room, item_type: False
    assert k.refused() == "mode"


def rejoined(k):
    k.approve()
    k.auto()
    k.agreement = OUT  # left
    assert k.refused() == "not_approved"
    k.agreement = Agreement("f" * 64, "f" * 64)  # and admitted again
    assert k.refused() == "not_approved"
    k.auto()
    assert k.run().how == "auto"  # ticked again, without the old pin


def opted_in_again(k):
    k.approve()
    k.auto()
    # The same membership, but the room was lowered and we opted in again.
    k.agreement = Agreement(k.agreement.membership, "e" * 64)
    assert k.refused() == "not_approved"
    assert k.skills.rows(k.room)["auto_approve"] is False


def taken_back_after_leaving(k):
    k.approve()
    k.auto()
    k.agreement = OUT
    k.skills.syncs = type("Gone", (), {"for_room": lambda *_: None})()
    k.auto(False)
    k.skills.unapprove(k.room, "deploy")
    saved = load_room_settings(k.state_dir, k.room)
    assert (saved.approved_skills, saved.skill_auto_approve) == ({}, False)


def off_while_a_run_waits(k):
    k.auto()
    got = []
    with k.env.sync.lock:  # the scanner is busy, so the run has to wait
        waiting = threading.Thread(target=lambda: got.append(k.refused()))
        waiting.start()
        waiting.join(0.2)
        update_room_settings(k.state_dir, k.room, lambda s: replace(s, skill_auto_approve=False))
    waiting.join()
    assert got == ["not_approved"]  # it read the setting after waiting, not before
    with CHANGE_LOCK:  # and turning it off takes its turn behind a run
        off = threading.Thread(target=k.auto, args=(False,))
        off.start()
        off.join(0.2)
        assert off.is_alive()
    off.join()


def junction_skill_folder(k):
    k.auto()
    folder, elsewhere = k.env.folder / "skills" / "deploy", k.env.tmp / "elsewhere"
    folder.rename(elsewhere)
    make_dir_link(elsewhere, folder)
    assert k.refused() == "not_synced"


CASES = [
    never_approved,
    approved_unchanged,
    changed_by(lambda k: k.env.put(STEPS, b"edited\n", (k.steps.item,))),
    changed_by(lambda k: k.env.put("skills/deploy/extra.md", b"added\n")),
    changed_by(lambda k: k.env.tombstone(STEPS, (k.steps.item,))),
    changed_by(
        lambda k: (
            k.env.tombstone(STEPS, (k.steps.item,)),
            k.env.put("skills/deploy/notes/moves.md", b"step one\n"),
        )
    ),
    changed_by(lambda k: k.env.post(STEPS, b"announced only\n", (k.steps.item,))),
    live_edit_before_scan,
    damaged_by(lambda p: p.write_bytes(p.read_bytes().replace(b'"data": "', b'"data": "AAAA'))),
    damaged_by(lambda p: p.write_bytes(p.read_bytes()[:40])),
    damaged_by(lambda p: p.unlink()),
    swapped_copy,
    stale_review,
    auto_without_pin,
    auto_off_again,
    auto_missing_bytes,
    auto_conflict,
    mode_lowered,
    not_opted_in,
    rejoined,
    opted_in_again,
    taken_back_after_leaving,
    off_while_a_run_waits,
    junction_skill_folder,
]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.__name__)
def test_run_security_table(tmp_path, case):
    case(Kit(tmp_path))
