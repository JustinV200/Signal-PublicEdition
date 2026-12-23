"""The room as it is right now, for one dialog: who it is about, and our lines about the room.

Part of rooms/actions/asking. A dialog's question is built twice from fresh reads, and these
are what both builds say. `RoomNow` wraps one /admin/view reply.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from signal_console.rooms import RoomsError
from signal_console.rooms.errors import daemon_error
from signal_console.rooms.power import NAME_CUT, Question, said
from signal_console.rooms.reads import RoomReads
from signal_console.rooms.shapes import person

NOT_THERE_WORDS = "That person isn't in this room any more."


@dataclass(frozen=True)
class RoomNow:
    """One /admin/view reply and the room it is about."""

    room: str
    view: Mapping[str, Any]

    @classmethod
    async def read(cls, reads: RoomReads) -> "RoomNow":
        """A fresh view; raises the read's `RoomsError`."""
        return cls(reads.room or "", await reads.get("/admin/view"))

    @property
    def you(self) -> tuple[str, str]:
        """Your role and mode here, so leaving and rejoining during a dialog is noticed."""
        own = self.view["you"]
        rows = self.view["members"]
        mode = next((row["mode"] for row in rows if row["key"] == own["key"]), "")
        return own["role"], mode

    @property
    def is_owner(self) -> bool:
        return self.view["you"]["role"] == "owner"

    @property
    def trusted(self) -> list[str]:
        """The keys of the Full trust members but you, sorted: who gets work and files here.

        A row's mode is what that member actually runs at, so one who hasn't opted in isn't
        counted.
        """
        own = self.view["you"]["key"]
        rows = self.view["members"]
        return sorted(r["key"] for r in rows if r["mode"] == "full_trust" and r["key"] != own)

    def member(self, key: str) -> Mapping[str, Any]:
        """The raw row of a member or a removed one.

        Raises:
            RoomsError: 409 `refused` when the view has neither.
        """
        for row in (*self.view["members"], *self.view["kicked"]):
            if row.get("key") == key:
                return row
        raise RoomsError(409, "refused", NOT_THERE_WORDS)

    def _shown_key(self, key: str, form: str) -> str:
        found = person(self.member(key))
        if not found or not found[form]:
            raise daemon_error()  # never a dialog that can't say which key
        return found[form]

    def key_line(self, key: str) -> str:
        """`Key: <full fingerprint>`, ours and always above the name."""
        return f"Key: {self._shown_key(key, 'keyFull')}"

    def short_key(self, key: str) -> str:
        return self._shown_key(key, "keyShort")

    def member_line(self, key: str, label: str = "Member") -> str:
        """The member's own name, labelled."""
        return said(label, self.member(key).get("name") or "", NAME_CUT)

    def question(
        self,
        title: str,
        fixed: tuple[str, ...],
        theirs: tuple[str, ...] = (),
        compared: tuple[Any, ...] = (),
    ) -> Question:
        """A `Question` that ends with the room's id, then (not compared) its name."""
        name = self.view.get("name")
        return Question(
            title,
            fixed=(*fixed, f"Room id: {self.room[:16]}"),
            theirs=theirs,
            room=(
                said("Room name", name, NAME_CUT)
                if isinstance(name, str)
                else "Room name: couldn't be read",
            ),
            compared=(self.you, *compared),
        )


@dataclass(frozen=True)
class Tools:
    """Whether room full auto is on, and the picks: what an approved skill would run with."""

    is_known: bool
    full_auto: bool = False
    picks: tuple[str, ...] = ()

    @classmethod
    async def read(cls, reads: RoomReads) -> "Tools":
        """From /agent/access; a failed read, or no such route, is "not known"."""
        answer = await reads.maybe("/agent/access")
        if not answer.is_known or answer.value is None:
            return cls(False)
        value = answer.value
        return cls(True, value["room_full_auto"], tuple(value["tool_picks"]))

    def line(self) -> str:
        if not self.is_known:
            return "Couldn't check whether room full auto is on."
        if self.full_auto:
            return "Room full auto is on, so it runs with every tool, without asking you."
        return "It runs with the tools you allowed in this room."
