"""One install's view of its rooms' skills: list, review, the dialog words, approve.

Part of skills/. Nothing here signs or syncs anything: an approval is a hash pinned in this
install's room settings plus a frozen copy. Approvals count only under the agreement they were
given in (`choices/`), so they don't come back after a leave and rejoin or a lowered mode.

Lock order, everywhere: CHANGE_LOCK, then the room's sync lock, then the room lock (`agreed`)
and the locks `can_post` and the settings store take inside. Whatever decides a grant or a run is
read inside the first two.
"""

import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from signal_rooms.choices import (
    OUT,
    Agreement,
    ChoiceRefused,
    agreed,
    change_choices,
    read_choices,
)
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.files import FILE_VERSION, FileSync, RoomContent
from signal_rooms.identity import fingerprint
from signal_rooms.skills import views
from signal_rooms.skills.catalog import RoomSkill, room_skills
from signal_rooms.skills.frozen import FrozenStore
from signal_rooms.skills.model import NAME_PATTERN, SkillRefused
from signal_rooms.skills.reading import read_snapshot
from signal_rooms.store import RoomSettings, get_room, update_room_settings
from signal_rooms.sync import ROOM_NOT_READY

# One per process: an approve, unapprove or run must not see another's half-done pin and copy.
CHANGE_LOCK = threading.Lock()
MODE_REASON = "Skills need this room at Full trust, and your opt-in to it."
LIST_WAIT_S = 0.5  # then the list goes out without descriptions
_SHORT_FINGERPRINT = 9  # two groups, like the chat's author labels


def _author(key: str) -> str:
    return fingerprint(bytes.fromhex(key))[:_SHORT_FINGERPRINT]


class RoomSkills:
    """The skills of every room we're in.

    `syncs` is the files worker (`for_room`); `agreed(room_id)` yields what we have agreed to in
    the room now, holding the room's lock for the block (see `choices.agreed`);
    `folder_missing(room_id)` is `RoomSet.folder_missing`.
    """

    def __init__(
        self,
        state_dir: Path,
        syncs: Any,
        content: RoomContent,
        agreed: Callable[[str], AbstractContextManager[Agreement | None]],
        folder_missing: Callable[[str], str | None] = lambda room_id: None,
    ) -> None:
        self.state_dir, self.syncs, self.content = state_dir, syncs, content
        self.agreed = agreed
        self.folder_missing = folder_missing
        self.frozen = FrozenStore(state_dir)

    def member_sync(self, room_id: str) -> FileSync:
        """The room's FileSync. Raises SkillRefused ("mode") unless we're a member."""
        sync = self.syncs.for_room(room_id)
        if sync is None:
            raise SkillRefused("mode", "You aren't a member of that room.")
        return sync

    def open_sync(self, room_id: str) -> FileSync:
        """Like `member_sync`, and the room must be at Full trust for us too."""
        sync = self.member_sync(room_id)
        self.check_open(room_id)
        return sync

    def check_open(self, room_id: str) -> None:
        """Raise SkillRefused ("mode") unless we're at Full trust in the live room."""
        if not self.content.can_post(room_id, FILE_VERSION):
            raise SkillRefused("mode", self.content.held_words(room_id) or MODE_REASON)

    def found(self, sync: FileSync) -> dict[str, RoomSkill]:
        """The room's skills now. Hold `sync.lock` when acting on the result."""
        return room_skills(*sync.view(self.content))

    def find(self, sync: FileSync, name: str) -> RoomSkill:
        """The skill `name`. The caller holds `sync.lock`. Raises SkillRefused ("no_skill")."""
        skill = self.found(sync).get(name)
        if skill is None:
            raise SkillRefused("no_skill", "There is no skill of that name in this room.")
        return skill

    def settings(self, room_id: str) -> RoomSettings:
        """The room's settings, with only the approvals that count now. Raises StoreError."""
        with self.agreed(room_id) as agreement:
            return read_choices(self.state_dir, room_id, agreement)

    def _grant(self, room_id: str, change: Callable[[RoomSettings], RoomSettings]) -> None:
        """Save an approval under the current agreement. Raises SkillRefused ("mode")."""
        with self.agreed(room_id) as agreement:
            try:
                change_choices(self.state_dir, room_id, agreement, change)
            except ChoiceRefused as refusal:
                raise SkillRefused("mode", str(refusal)) from refusal

    def _check_known(self, room_id: str) -> None:
        """Taking an approval back works for any room we list, including one we've left."""
        if get_room(self.state_dir, room_id) is None:
            raise SkillRefused("mode", "You have no room with that id.")

    def rows(self, room_id: str) -> dict[str, Any]:
        """`{available, reason, auto_approve, skills}`; below Full trust, no skills.

        Raises:
            SkillRefused: "not_ready" for a member's room that isn't open yet, or whose folder
                is missing. It can also show for about 5 s after a kick, until the rooms index
                says we're out.
        """
        try:
            sync = self.open_sync(room_id)
        except SkillRefused as refusal:
            # A room that isn't open looks like one below Full trust, and hides our saved ticks.
            if self.syncs.for_room(room_id) is not None and self._is_out(room_id):
                words = self.folder_missing(room_id) or ROOM_NOT_READY
                raise SkillRefused("not_ready", words) from refusal
            auto = self.settings(room_id).skill_auto_approve
            return {"available": False, "reason": str(refusal), "auto_approve": auto, "skills": []}
        auto, skills = self._listed(room_id, sync)
        return {"available": True, "reason": None, "auto_approve": auto, "skills": skills}

    def _listed(self, room_id: str, sync: FileSync) -> tuple[bool, list[dict[str, Any]]]:
        """(auto-approve, the list rows). Never waits long for the file lock."""
        held = sync.lock.acquire(timeout=LIST_WAIT_S)
        try:
            settings = self.settings(room_id)
            # Without the lock no file is opened: on Windows an open file can't be replaced, so
            # a list could make a download or an import fail.
            folder = sync.folder if held else None
            skills = [views.row(folder, s, settings) for s in self.found(sync).values()]
        finally:
            if held:
                sync.lock.release()
        return settings.skill_auto_approve, skills

    def _is_out(self, room_id: str) -> bool:
        """Whether we aren't in the room as far as we can tell (or can't tell yet)."""
        with self.agreed(room_id) as agreement:
            return agreement is None or agreement == OUT

    def review(self, room_id: str, name: str) -> dict[str, Any]:
        """Every file of the skill, with its text, for the owner to read.

        Raises:
            SkillRefused: no such skill, or it has a problem.
        """
        sync = self.open_sync(room_id)
        with sync.lock:
            skill = self.find(sync, name)
            if skill.problem:
                raise SkillRefused(*skill.problem)
            snapshot = read_snapshot(sync.folder, skill)
        authors = [_author(entry.version.author) for entry in skill.files]
        return views.review(skill, snapshot, authors)

    def preview(self, room_id: str, op: str, name: str | None, digest: str | None) -> dict:
        """The dialog's words for `op` ("approve" or "auto_approve_on")."""
        try:
            sync = self.open_sync(room_id)
            if op == "auto_approve_on":
                return views.auto_preview()
            with sync.lock:
                skill = self.find(sync, name or "")
            _check_approvable(skill, digest)
        except SkillRefused as refusal:
            return views.refused_preview(op, str(refusal))
        authors = sorted({_author(entry.version.author) for entry in skill.files})
        return views.approve_preview(skill, authors)

    def approve(self, room_id: str, name: str, digest: str) -> dict[str, Any]:
        """Pin `digest` (what the review showed) and freeze those bytes.

        Raises:
            SkillRefused: "changed" when the skill is no longer that hash, or it can't be read.
        """
        with CHANGE_LOCK:
            sync = self.member_sync(room_id)
            with sync.lock:
                self.check_open(room_id)
                skill = self.find(sync, name)
                _check_approvable(skill, digest)
                snapshot = read_snapshot(sync.folder, skill)
                self.frozen.save(room_id, name, snapshot)
                self._grant(
                    room_id,
                    lambda s: replace(s, approved_skills={**s.approved_skills, name: digest}),
                )
            self.frozen.prune(room_id, name, keep=digest)
        return {"name": name, "digest": digest}

    def unapprove(self, room_id: str, name: str) -> dict[str, Any]:
        """Drop the pin, then the frozen copies. Works at any mode, and after leaving."""
        if not NAME_PATTERN.fullmatch(name):
            raise SkillRefused("bad_name", "That isn't a skill name.")

        def drop(settings: RoomSettings) -> RoomSettings:
            kept = {k: v for k, v in settings.approved_skills.items() if k != name}
            return replace(settings, approved_skills=kept)

        with CHANGE_LOCK:
            self._check_known(room_id)
            update_room_settings(self.state_dir, room_id, drop)
            self.frozen.prune(room_id, name, keep=None)
        return {"name": name}

    def set_auto_approve(self, room_id: str, on: bool) -> dict[str, Any]:
        """Turn auto-approve on (Full trust only) or off (always)."""
        with CHANGE_LOCK:
            if on:
                sync = self.member_sync(room_id)
                with sync.lock:
                    self.check_open(room_id)
                    self._grant(room_id, lambda s: replace(s, skill_auto_approve=True))
            else:
                self._check_known(room_id)
                update_room_settings(
                    self.state_dir, room_id, lambda s: replace(s, skill_auto_approve=False)
                )
        return {"auto_approve": on}


def _check_approvable(skill: RoomSkill, digest: str | None) -> None:
    """Refuse a skill that isn't `digest` any more, or that has a problem."""
    if skill.digest != digest:
        raise SkillRefused("changed", "The skill changed since you reviewed it. Review it again.")
    if skill.problem:
        raise SkillRefused(*skill.problem)


def room_skills_for(context: DaemonContext) -> RoomSkills:
    """A RoomSkills over the daemon's `files`, `room_content` and `sync` components."""
    return RoomSkills(
        context.state_dir,
        context.component("files"),
        context.component("room_content"),
        partial(agreed, context.component("sync")),
        lambda room_id: context.component("sync").rooms.folder_missing(room_id),
    )
