"""Test kit for skills: an Env holding one two-file skill, and the RoomSkills over it."""

from contextlib import nullcontext

import pytest
from fakes.content_room import pub
from fakes.transfer_env import Env

from signal_rooms.choices import Agreement
from signal_rooms.skills import RoomSkills, SkillRefused, prepare_run
from signal_rooms.store import RoomEntry, add_room

SKILL, STEPS = "skills/deploy/SKILL.md", "skills/deploy/notes/steps.md"


class Kit:
    """An Env holding one two-file skill, and the RoomSkills over it."""

    def __init__(self, tmp_path) -> None:
        self.env = Env(tmp_path)
        self.room = self.env.room_id
        self.state_dir = tmp_path / "state"
        syncs = type("Syncs", (), {"for_room": lambda _, room: self.env.sync})()
        folder = str(self.env.folder)
        add_room(self.state_dir, RoomEntry(self.room, "room", folder, "member", 1))
        # What we agreed to, named after the entry that admitted us; a test changes it to
        # leave (OUT), rejoin or opt in again.
        room = self.env.content.room
        admitted_by = room.view().current().admitted[pub(room.owner)]
        self.agreement = Agreement(admitted_by, admitted_by)
        self.skills = RoomSkills(
            self.state_dir, syncs, self.env.content, lambda _: nullcontext(self.agreement)
        )
        self.skill = self.env.put(SKILL, b"# Deploy\n")
        self.steps = self.env.put(STEPS, b"step one\n")

    def digest(self) -> str:
        return self.skills.rows(self.room)["skills"][0]["digest"]

    def approve(self) -> None:
        self.skills.approve(self.room, "deploy", self.digest())

    def auto(self, on: bool = True) -> None:
        self.skills.set_auto_approve(self.room, on)

    def run(self):
        return prepare_run(self.skills, self.room, "deploy")

    def refused(self) -> str:
        with pytest.raises(SkillRefused) as caught:
            self.run()
        return caught.value.code

    def frozen(self):
        [path] = (self.state_dir / "rooms" / self.room / "skills" / "deploy").glob("*.json")
        return path


def texts(run) -> dict:
    return {f.path: f.text for f in run.files}
