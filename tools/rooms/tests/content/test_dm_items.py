"""What may be posted in a direct message, with its folder off and on."""

import pytest
from fakes.rules_script import NODE, OWNER, RECOVERY, A, Script, recovery_key

from signal_rooms.content import TYPE_MIN_MODE
from signal_rooms.content.rules import type_problem
from signal_rooms.log.rules import effective_mode
from signal_rooms.sync.drops import allows


@pytest.mark.parametrize(
    ("folder", "allowed"),
    [(False, {"chat", "receipt_batch"}), (True, {"chat", "receipt_batch", "file_version"})],
)
def test_item_types(folder, allowed):
    script = Script()
    script.add(OWNER, "create", name="Direct message", mode="chat_only", endpoint=NODE,
               recovery_key=recovery_key(RECOVERY), dm_with=A, dm_node=NODE)  # fmt: skip
    script.add(A, "dm_join", endpoint=NODE, name="A")
    if folder:
        script.add(OWNER, "dm_folder", on=True)
        script.add(A, "dm_folder", on=True)
    state = script.state
    for item_type in TYPE_MIN_MODE:
        may = item_type in allowed
        assert (type_problem(state, A, item_type, current=False) is None) == may, item_type
        assert allows(item_type, effective_mode(state, A)) == may, item_type
