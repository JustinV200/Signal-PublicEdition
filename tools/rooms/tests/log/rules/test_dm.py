"""The direct message security table: who may do what in one, and what stays out of rooms."""

import pytest
from fakes.rules_script import NODE, OWNER, RECOVERY, A, C, Script, ScriptEntry, recovery_key

from signal_rooms.log.entries import OPS
from signal_rooms.log.rules import effective_mode

ALLOWED_IN_A_DM = {"create", "dm_join", "dm_folder", "leave"}
JOIN = {"endpoint": NODE, "name": "A"}


def _dm(joined: bool = True) -> Script:
    """OWNER's direct message to A."""
    script = Script()
    script.add(OWNER, "create", name="Direct message", mode="chat_only", endpoint=NODE,
               recovery_key=recovery_key(RECOVERY), dm_with=A, dm_node=NODE)  # fmt: skip
    if joined:
        script.add(A, "dm_join", **JOIN)
    return script


def _bare(script: Script, author: str, op: str) -> str | None:
    """The rules' answer for an op with no fields: the gate answers before they are read."""
    chain = frozenset(e.hash for e in script.entries)
    entry = ScriptEntry("f" * 64, author, {"op": op, "seq": 9}, chain)
    return script.rules.check(script.state, entry)


@pytest.mark.parametrize("op", sorted(set(OPS) - ALLOWED_IN_A_DM))
def test_every_other_op_is_refused_in_a_direct_message(op):
    script = _dm()
    for author in (OWNER, A, C):  # the creator, the other person, a stranger
        assert _bare(script, author, op) == "not in a direct message"


@pytest.mark.parametrize("op", ["dm_join", "dm_folder"])
def test_dm_ops_are_refused_in_a_room(op):
    script = Script.standard()
    for author in (OWNER, A, C):
        assert _bare(script, author, op) == "only in a direct message"


def test_only_the_named_person_joins_and_only_once():
    script = _dm(joined=False)
    for author in (C, OWNER):
        assert script.try_(author, "dm_join", **JOIN) is not None
    assert script.try_(C, "dm_folder", on=True) == "author isn't a member"
    script.add(A, "dm_join", **JOIN)
    assert script.try_(A, "dm_join", **JOIN) is not None


@pytest.mark.parametrize("leaver", [OWNER, A])
def test_either_leave_ends_it_without_a_recovery_code(leaver):
    script = _dm()
    script.add(leaver, "leave")
    assert script.state.ended
    other = A if leaver == OWNER else OWNER
    assert script.try_(other, "dm_folder", on=True) == "the room has ended"


@pytest.mark.parametrize(
    ("steps", "on"),
    [
        ([(OWNER, True)], False),
        ([(OWNER, True), (A, True)], True),
        ([(OWNER, True), (A, True), (A, False)], False),  # either turns it off alone
        ([(OWNER, True), (A, True), (A, False), (A, True)], False),  # it takes two new yeses
        ([(OWNER, True), (A, False), (A, True)], False),  # an off beside a yes clears it
        ([(OWNER, True), (A, True), (OWNER, False), (OWNER, True), (A, True)], True),
    ],
)
def test_the_folder_needs_both_and_any_off_clears_both(steps, on):
    script = _dm()
    for author, yes in steps:
        script.add(author, "dm_folder", on=yes)
    for key in (OWNER, A):
        assert effective_mode(script.state, key) == ("chat_folder" if on else "chat_only")
