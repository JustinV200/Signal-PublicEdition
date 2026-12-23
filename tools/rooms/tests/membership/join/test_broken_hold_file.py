"""Making or joining a room with a broken restore hold file says which file and how to fix it."""

import pytest
from fakes.join_steps import new_room, pair

from signal_rooms.membership.join import create_room
from signal_rooms.membership.join.deps import JoinError

FIX = r'restore-hold\.json.*Replace its contents with \{"v": 1\}'


def _break(node) -> None:
    (node.install.state_dir / "restore-hold.json").write_text("{broken", encoding="utf-8")


def test_create_and_join_say_how_to_fix_a_broken_hold_file(join_cluster) -> None:
    cluster = join_cluster("ab")
    _, code = new_room(cluster)
    _break(cluster["a"])
    with pytest.raises(JoinError, match=FIX):
        create_room(cluster["a"].deps, "Second", "secure")
    _break(cluster["b"])
    with pytest.raises(JoinError, match=FIX):
        pair(cluster, "b", code)
