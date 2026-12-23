"""The /choices routes: who may mark a notice as seen, and one round trip."""

from dataclasses import replace
from types import SimpleNamespace

from fakes.agreed_room import engine_for
from fakes.fake_rules import DagBuilder
from fakes.rules_script import NODE, OWNER, RECOVERY, recovery_key

from signal_rooms.choices import agreed, change_choices
from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.api.routes.choices import ROUTES
from signal_rooms.store import RoomEntry, add_room

ROOM = "ef" * 32
BY_PATH = {route.path: route for route in ROUTES}


def test_only_the_console_marks_a_notice_seen():
    assert Caller.CLI in BY_PATH["/choices/notice"].callers
    assert Caller.CONSOLE in BY_PATH["/choices/notice/seen"].callers
    assert Caller.CLI not in BY_PATH["/choices/notice/seen"].callers


def test_a_notice_is_read_and_marked_seen(tmp_path):
    dag = DagBuilder()
    create = dag.add(
        OWNER, "create", None, name="R", mode="full_trust", endpoint=NODE,
        recovery_key=recovery_key(RECOVERY),
    )  # fmt: skip

    def engine():
        built = engine_for(dag.verified(), OWNER)
        built.rooms[ROOM] = built.rooms.pop("room")
        return built

    add_room(tmp_path, RoomEntry(ROOM, "Team", str(tmp_path), "member", 1))
    with agreed(engine(), ROOM) as agreement:
        change_choices(tmp_path, ROOM, agreement, lambda s: replace(s, tool_picks=("Read",)))
    context = SimpleNamespace(state_dir=tmp_path, components={"sync": engine()})
    notice, seen = BY_PATH["/choices/notice"].handler, BY_PATH["/choices/notice/seen"].handler
    assert notice(context, {"room": ROOM}) == {"reset": None}
    dag.add(OWNER, "mode_change", create, mode="secure")
    context.components["sync"] = engine()
    reset = notice(context, {"room": ROOM})["reset"]
    assert (reset["why"], reset["dropped"]) == ("mode", ["tool_picks"])
    assert seen(context, {"room": ROOM, "id": reset["id"]}) == {"reset": None}
