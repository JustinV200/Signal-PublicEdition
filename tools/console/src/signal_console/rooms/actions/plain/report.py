"""Your join report's ticks: one part on or off, or nothing at all.

Part of rooms/actions/plain. A part is changed by reading the ticks and writing them back under
one lock; `nothing` reads nothing, so it always goes out.
"""

import asyncio
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from signal_console.rooms import bad_request, choice_field, flag_field, only_fields
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.power import read_under_lock
from signal_console.rooms.shapes import report_opt_in

PATH = "/report/opt-in"
PARTS = ("files", "information", "scripts")
# A full path: on Windows a drive letter and a slash, elsewhere one leading slash. Either way it
# refuses \\host\share and //host (and on Windows \\?\, \\.\pipe and C:x), so nothing typed
# here reaches over the network or to a Windows device.
_LOCAL_PATH = re.compile(r"[A-Za-z]:[\\/]" if sys.platform == "win32" else r"/(?!/)")
MAX_PATHS = MAX_SCRIPTS = 64
MAX_PATH_CHARS = 1000
MAX_INFORMATION_CHARS = 4000
MAX_SCRIPT_NAME, MAX_SCRIPT_ABOUT = 80, 200


async def _files(value: object) -> list[str]:
    """The typed paths, when every line is a file on this PC; the line number otherwise."""
    if not isinstance(value, list) or len(value) > MAX_PATHS:
        raise bad_request(f"files must be a list of at most {MAX_PATHS} paths")
    for number, path in enumerate(value, 1):  # every line, before the disk is touched at all
        if not (
            isinstance(path, str)
            and _LOCAL_PATH.match(path)
            and len(path) <= MAX_PATH_CHARS
            and "\0" not in path
        ):
            raise _no_file(number)
    if missing := await asyncio.to_thread(_first_missing, value):
        raise _no_file(missing)
    return value


def _first_missing(paths: list[str]) -> int | None:
    for number, path in enumerate(paths, 1):
        try:
            if not Path(path).is_file():
                return number
        except OSError:
            return number
    return None


def _no_file(number: int) -> Exception:
    return bad_request(f"Line {number}: that isn't a file on this PC.")  # never the path


def _information(value: object) -> str:
    if not isinstance(value, str) or len(value) > MAX_INFORMATION_CHARS:
        raise bad_request(f"information must be at most {MAX_INFORMATION_CHARS} characters")
    return value


def _is_script(row: object) -> bool:
    if not isinstance(row, dict) or not row.keys() <= {"name", "about"}:
        return False
    name, about = row.get("name"), row.get("about")
    return (
        isinstance(name, str)
        and 0 < len(name) <= MAX_SCRIPT_NAME
        and (about is None or (isinstance(about, str) and len(about) <= MAX_SCRIPT_ABOUT))
    )


def _scripts(value: object) -> list[dict[str, Any]]:
    if (
        not isinstance(value, list)
        or len(value) > MAX_SCRIPTS
        or not all(_is_script(row) for row in value)
    ):
        raise bad_request(f"scripts must be at most {MAX_SCRIPTS} of {{name, about}}")
    # The daemon requires `about`, as text or null; it refuses a missing key and "".
    return [{"name": row["name"], "about": row.get("about") or None} for row in value]


async def _content(body: Mapping[str, Any], part: str) -> dict[str, Any]:
    """The part's own content as typed, checked; {} when none was sent."""
    if part not in body:
        return {}
    value = body[part]
    if part == "files":
        return {part: await _files(value)}
    return {part: _information(value) if part == "information" else _scripts(value)}


async def _report(call: Call) -> dict[str, Any]:
    body = call.body
    if "nothing" in body:
        only_fields(body, ("nothing",))
        if body["nothing"] is not True:
            raise bad_request("nothing must be true")
        return _reply(await take_back(call, PATH, {"room": call.room, "ticked": []}))
    part = choice_field(body, "part", PARTS)
    only_fields(body, ("part", "on", part))  # another part's content is a mistake
    is_on = flag_field(body, "on")
    # Turning a part off sends no content, so the daemon keeps what it has; none is checked
    # either, so an odd line can't stop an untick.
    content = await _content(body, part) if is_on else {}
    async with call.service.locks.of(call.room or "", PATH):
        mine = await read_under_lock(call.reads().get("/report/mine"))
        ticked = set(mine["opt_in"]["ticked"])
        ticked = ticked | {part} if is_on else ticked - {part}
        change = {"room": call.room, "ticked": [name for name in PARTS if name in ticked]}
        return _reply(await call.write(PATH, {**change, **content}))


def _reply(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw.get("ticked"), list):  # never read as "nothing is ticked"
        raise unreadable(PATH)
    return {"optIn": report_opt_in(raw)}


ACTION = Action(
    "{room}/report", frozenset({"part", "on", "nothing", *PARTS}), _report, ("settings",)
)
