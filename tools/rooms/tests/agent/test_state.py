"""AgentState: a damaged file is left alone."""

import pytest

from signal_rooms.agent.state import AgentState
from signal_rooms.paths import room_state_dir

ROOM = "ab" * 32


@pytest.mark.parametrize("content", ["not json", '{"v": 1}'])
def test_a_damaged_file_runs_nothing_and_is_kept(tmp_path, content):
    path = room_state_dir(tmp_path, ROOM) / "agent.json"
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")
    state = AgentState(tmp_path, ROOM)
    assert state.broken and state.unfinished() == ()
    with pytest.raises(OSError):
        state.take("cd" * 32, "ef" * 32, 1, True)
    assert path.read_text(encoding="utf-8") == content
