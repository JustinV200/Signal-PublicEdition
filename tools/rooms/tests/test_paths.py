"""rooms_home follows its env var; room_state_dir refuses ids that could escape the folder."""

import pytest

from signal_rooms import paths

ROOM_ID = "ab" * 32


def test_rooms_home_honours_the_env(rooms_home):
    assert paths.rooms_home() == rooms_home.resolve()


def test_room_state_dir_is_under_rooms(tmp_path):
    assert paths.room_state_dir(tmp_path, ROOM_ID) == tmp_path / "rooms" / ROOM_ID


@pytest.mark.parametrize("room_id", ["../x", "AB" * 32, "ab" * 31 + "a", "ab" * 32 + "\n", ""])
def test_room_state_dir_refuses_bad_ids(tmp_path, room_id):
    with pytest.raises(ValueError):
        paths.room_state_dir(tmp_path, room_id)
