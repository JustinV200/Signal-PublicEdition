"""Every route the page's reads ask, answered badly in every way: what can't be checked says so.

The one test of the rule in rooms/reads/calls (its README has it in words). A new read or field
needs its line in LOST (fakes/rooms_costs.py).
"""

import asyncio
from typing import Any

import pytest
from fakes.rooms_costs import (
    APPROVALS,
    LOST,
    NO_ROUTE,
    PARTLY,
    QUIET_HERE,
    SAYS_SO,
    SHOWN,
)
from fakes.rooms_full import FULL, HONEST, LATER, NOT_ALL, spoiled
from fakes.rooms_samples import ROOM

from signal_console.rooms import RoomsError
from signal_console.rooms.reads import (
    PART_NAMES,
    ExtraLimits,
    RoomReads,
    part_readers,
    read_advanced,
    read_head,
    read_join,
    read_listing,
    read_people,
    read_preview,
    read_settings,
    read_skill,
    read_summary,
    read_thread,
    read_tools,
    together,
)
from signal_console.rooms.reads.calls.whole import MEMBER_FED, WHOLE
from signal_console.server.tool_pages import read_part


async def read_room(service) -> dict[str, Any]:
    """The head and every part, as `GET /api/rooms/{room}` reads them."""
    reads = RoomReads(service.client, ROOM).limited(ExtraLimits())
    readers = part_readers(service, reads)
    names = PART_NAMES[1:]
    head, *parts = await together(read_head(reads), *(read_part(readers[n]) for n in names))
    return {"head": head, **dict(zip(names, parts, strict=True))}


def in_room(read, *args):
    return lambda service: read(RoomReads(service.client, ROOM), *args)


READS = {
    "list": read_listing,
    "room": read_room,
    "thread": lambda service: read_thread(service, ROOM, {}),
    "agent_thread": lambda service: read_thread(service, ROOM, {"thread": "agent"}),
    "advanced": read_advanced,
    "settings": read_settings,
    "invitable": lambda service: read_people(service, ROOM),
    "tools": read_tools,
    "join": in_room(read_join),
    "summary": in_room(read_summary, "join"),
    "opt_in": in_room(read_summary, "opt_in"),
    "skill": in_room(read_skill, {"name": "triage"}),
    "preview": in_room(read_preview, {"op": "kick", "fields": {}}),
}


def sort_fields(name: str, shown: Any, values: dict[str, Any], unknown: set[str]) -> None:
    """Put each field's value in `values`, and what the page is told it can't know in `unknown`."""
    is_object = isinstance(shown, dict)
    if isinstance(shown, RoomsError) or (is_object and shown.get("ok") is False):
        unknown.add(name)
    elif is_object and "ok" in shown:
        sort_fields(name, shown["data"], values, unknown)
    elif is_object and ("unchecked" in shown or "head" in shown):
        unknown.update(f"{name}.{field}" for field in shown.get("unchecked", ()))
        for field in shown.keys() - {"unchecked"}:
            sort_fields(f"{name}.{field}", shown[field], values, unknown)
    elif isinstance(shown, list) and shown and "unchecked" in (shown[0] or ()):
        for row in shown:
            sort_fields(name, row, values, unknown)
    else:
        values[name] = shown


async def what_is_shown(service, path: str) -> tuple[dict[str, Any], set[str]]:
    """The reads that ask `path`, sorted."""
    service.listing_hold.drop()
    names = {field.split(".")[0] for field in {*LOST[path].split(), *SAYS_SO.get(path, ())}}
    shown = await asyncio.gather(
        *(READS[name](service) for name in sorted(names)), return_exceptions=True
    )
    values: dict[str, Any] = {}
    unknown: set[str] = set()
    for name, part in zip(sorted(names), shown, strict=True):
        if isinstance(part, BaseException) and not isinstance(part, RoomsError):
            raise part
        sort_fields(name, part, values, unknown)
    return values, unknown


def silent(good: dict[str, Any], values: dict[str, Any], unknown: set[str]) -> set[str]:
    """The fields that differ from the good page without anything saying so."""
    changed = {name for name in good if name not in values or values[name] != good[name]}
    return {n for n in changed if not any(f"{n}.".startswith(f"{u}.") for u in unknown)}


def answer_all(daemon, path: str) -> Any:
    """Give `daemon` the full room and return the good reply of `path`."""
    answers = {**FULL, **({path: LATER[path]} if path in LATER else {})}
    for known, reply in answers.items():
        daemon.answer(known, reply)
    return answers[path]


def test_every_route_is_here():
    assert LOST.keys() == WHOLE.keys() | {"/rooms/list"}
    assert LOST.keys() == FULL.keys() | LATER.keys()


@pytest.mark.parametrize("path", LOST)
async def test_a_bad_reply_is_never_good_news(console, rooms_daemon, busy, path):
    service, reply, says_so = console.services.rooms, None, SAYS_SO.get(path, set())
    reply = answer_all(rooms_daemon, path)
    good, unknown = await what_is_shown(service, path)
    assert not unknown

    async def check(what: str, allowed: tuple[str, ...], quiet: set[str]) -> None:
        values, unknown = await what_is_shown(service, path)
        assert unknown in [set(names.split()) for names in allowed], what
        assert silent(good, values, unknown) <= quiet, what

    busy.add(path)
    started = asyncio.get_running_loop().time()
    await check("hung", (LOST[path],), says_so)
    if all("." in name for name in LOST[path].split()):  # only fields and parts, no whole read
        assert asyncio.get_running_loop().time() - started < 5
    busy.clear()
    rooms_daemon.fail(path, 500)
    await check("500", (LOST[path],), says_so)
    rooms_daemon.refuse(path, "no")
    await check("refused", (LOST[path],), says_so)
    rooms_daemon.refuse(path, f"no route {path}")
    await check("no route", (NO_ROUTE.get(path, LOST[path]),), set(good))
    if path == "/events/list":
        rooms_daemon.answer(path, {**reply, "more": True})
        await check("cut short", (LOST[path],), says_so)
    if path in APPROVALS:
        return
    allowed = (LOST[path], PARTLY.get(path, LOST[path]), "")
    shown_missing, quiet_here = SHOWN.get(path, "").split(), QUIET_HERE.get(path, "").split()
    for place, word, changed in spoiled(reply):
        rooms_daemon.answer(path, changed)
        names = {place, f"{place}={word}"}
        may_differ = names & set(shown_missing)
        await check(
            f"{place} {word}",
            allowed[:2] if names & set(quiet_here) else allowed,
            set(good) if may_differ else says_so,
        )


@pytest.mark.parametrize(("path", "reply"), HONEST)
async def test_an_honest_reply_is_never_unchecked(console, rooms_daemon, busy, path, reply):
    answer_all(rooms_daemon, path)
    rooms_daemon.answer(path, reply)
    _, unknown = await what_is_shown(console.services.rooms, path)
    assert unknown == set()


@pytest.mark.parametrize(("path", "reply", "field", "kept"), NOT_ALL)
async def test_what_members_write_never_costs_the_good_rows(
    console, rooms_daemon, busy, path, reply, field, kept
):
    assert path in MEMBER_FED
    answer_all(rooms_daemon, path)
    rooms_daemon.answer(path, reply)
    values, unknown = await what_is_shown(console.services.rooms, path)
    assert field in unknown
    assert not unknown & {"room.files", "room.skills", "room.reports", "room.code"}
    assert len(values[field]["peers"] if field == "room.code.work" else values[field]) == kept
