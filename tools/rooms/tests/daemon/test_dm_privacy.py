"""A direct message's text reaches only the console: every route and every writer is tried."""

import asyncio
import json
from pathlib import Path

import pytest

from signal_rooms.daemon.api.request import Request
from signal_rooms.daemon.api.route_slots import RouteSlots
from signal_rooms.daemon.api.route_table import build_route_table, discover_route_modules, dispatch
from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.daemon.worker_runner import discover_worker_modules
from signal_rooms.events.store import EventStore, open_database

MARK = "very-private-words"
CONSOLE_PATHS = ("/chat/", "/presence/", "/files/", "/dm/")
NOT_MADE = {"sync", "pairing", "events"}  # given to the context by hand below


class NoService:
    """The install-level operations, none of which hold room content."""

    def __getattr__(self, name):
        def refuse(*args):
            raise ServiceError("no service here")

        return refuse


@pytest.fixture
def scene(make_world):
    """b's daemon context, with every worker's component, and a direct message holding MARK."""
    world = make_world()
    room = world.open("a", "b")
    world.open("b", "a")
    world.cluster.settle()
    world.post("a", room, MARK)
    world.cluster.settle()
    node = world.cluster["b"]
    state_dir = node.install.state_dir
    context = DaemonContext(
        node.install.identity, state_dir, NoService(), lambda: node.install.link, True
    )
    context.add_component("sync", node.engine)
    context.add_component("room_content", node.engine.content)
    context.add_component("pairing", node.pairing)
    workers = {module.__name__.rsplit(".", 1)[-1]: module for module in discover_worker_modules()}
    made = {name: m.make(context) for name, m in workers.items() if name not in NOT_MADE}
    store = EventStore(open_database(state_dir / "events.db"))
    collector, _ = workers["events"].make(context)._publish(store)
    for worker in (made["chat"], made["files"], made["admin"]):
        getattr(worker, "tick_all", getattr(worker, "tick", None))()
    collector.tick()
    yield world, context, room
    store.close()


def _ask(table, context, path, body, caller) -> str:
    """The route's reply, or its refusal, as text."""
    run = dispatch(table, context, Request(path, body, caller), RouteSlots(table))
    try:
        return json.dumps(asyncio.run(run))
    except Exception as error:  # any refusal or failure: only what it says matters here
        return f"{type(error).__name__}: {error}"


def test_the_cli_gets_nothing_and_the_console_only_four_kinds_of_route(scene):
    world, context, room = scene
    table = build_route_table(discover_route_modules())
    shared = world.cluster.room_id
    # Discovery reaches route subfolders too, or /code/share/* would go untried.
    assert {"/code/share", "/code/intent/start", "/files/deletes/send"} <= set(table)
    for path in table:
        assert _ask(table, context, path, {"room": room}, Caller.CLI) == (
            "ServiceError: No such room."
        ), path
        for body in ({}, {"room": shared}):
            assert MARK not in _ask(table, context, path, body, Caller.CLI), path
        if not path.startswith(CONSOLE_PATHS):
            assert _ask(table, context, path, {"room": room}, Caller.CONSOLE) == (
                "ServiceError: Not available in a direct message."
            ), path
    assert MARK in _ask(table, context, "/chat/list", {"room": room}, Caller.CONSOLE)


def test_nothing_outside_the_log_folder_holds_the_text(scene):
    world, context, room = scene
    log_folder = context.state_dir / "dm" / room[:16]
    homes = world.deps("b").rooms_home
    written = [p for top in (context.state_dir, homes) for p in Path(top).rglob("*")]
    for path in written:
        if path.is_file() and log_folder not in path.parents:
            assert MARK.encode() not in path.read_bytes(), path
    assert not list(log_folder.rglob("*.md"))  # no chat.md for a direct message
    assert room not in json.dumps(context.component("events").unread())
