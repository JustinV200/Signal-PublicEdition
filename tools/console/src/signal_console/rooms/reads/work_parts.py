"""The detail parts about the work: files, agent, skills, settings, code and waiting shares.

Part of rooms/reads.
"""

from typing import Any

from signal_console.rooms import RoomsError, RoomsService
from signal_console.rooms.errors import is_dm
from signal_console.rooms.reads.calls import (
    NONE,
    Answer,
    Field,
    RoomReads,
    checked,
    page_json,
    room_mode,
    saved_ui,
    shaped,
    together,
)
from signal_console.rooms.reads.dms import find_dm, members_of
from signal_console.rooms.reads.features import CLOSED, NO_FILES, NO_HELD_DELETES
from signal_console.rooms.shapes import (
    NAME_CHARS,
    agent_part,
    code_warning,
    code_work,
    held_deletes,
    iso,
    line,
    linked_repo,
    member_relay,
    names_of,
    payer,
    relay_limits,
    report_opt_in,
    room_access,
    room_file,
    skills_part,
    waiting_share,
    warning_of_event,
)

SHARED_PREFIX = "shared/"
WARNING_KINDS = ("overlap", "conflict")
WARNING_EVENTS_LIMIT = 50


async def _who_and_where(reads: RoomReads) -> tuple[dict[str, Any], Field]:
    """The files' authors by key, and the folder. A direct message has no view and isn't in
    the list of rooms, so both come from its /dm/list row."""
    try:
        view = await reads.view()
    except RoomsError as error:
        if not is_dm(error):
            raise
        row, is_older = find_dm(await reads.get("/dm/list"), reads.room or "")
        folder = None if is_older else row["files_folder"]
        return names_of(members_of(row)), Field(folder, True)

    def of_index(found: Any) -> str | None:
        entry = found and found.find(reads.room)
        return entry.folder if entry else None

    return names_of(view), checked(of_index, await reads.maybe_index())


async def files_part(reads: RoomReads) -> dict[str, Any]:
    """FilesPart."""
    listing, (names, folder), deletes = await together(
        reads.get_list("/files/list"),
        _who_and_where(reads),
        reads.maybe("/files/deletes", if_missing=NO_HELD_DELETES),
    )
    synced = listing.value["last_synced"]
    return page_json(
        rows=checked(lambda r: shaped(r, "rows", room_file, names), listing),
        lastSynced=None if synced is None else iso(synced),
        folder=folder,
        heldDeletes=checked(held_deletes, deletes),
    )


async def agent_status_part(reads: RoomReads) -> dict[str, Any]:
    """AgentPart; everything in it is required."""
    status, access, view = await together(
        reads.get("/agent/status"), reads.get("/agent/access"), reads.view()
    )
    model = view["settings"].get("model")
    return agent_part(status, access, names_of(view), view["you"]["key"], model)


async def room_skills_part(reads: RoomReads) -> dict[str, Any]:
    """RoomSkillsPart."""
    found = await reads.get_list("/skills/list")
    part = skills_part(found.value)
    return page_json(**{**part, "skills": Field(part["skills"], found.is_known)})


async def settings_part(service: RoomsService, reads: RoomReads) -> dict[str, Any]:
    """SettingsPart. Null and not in `unchecked`: this daemon has no such setting yet."""
    view, access, report, relay, sharing, ui = await together(
        reads.view(),
        reads.maybe("/agent/access", if_missing=NONE),
        reads.maybe("/report/mine", if_missing=NONE),
        reads.maybe("/member_relay/show", if_missing=NONE),
        reads.maybe("/code/share/setting", if_missing=NONE),
        saved_ui(service),
    )
    settings = view["settings"]
    paid_by = payer(settings.get("payer"))
    return page_json(
        mode=room_mode(view) or "chat_only",
        name=line(view.get("name"), NAME_CHARS),
        model=line(settings.get("model"), NAME_CHARS) or None,
        payer=Field(paid_by, settings.get("payer") is None or paid_by is not None),
        access=checked(lambda r: r and room_access(r), access),
        optIn=checked(_opt_in, report),
        email=ui.email,
        relay=checked(lambda r: r and member_relay(r), relay),
        relayLimits=relay_limits(ui.relay_limits),
        fileSharing=checked(lambda r: r and r["file_sharing"], sharing),
    )


async def _work_and_warnings(reads: RoomReads) -> tuple[Answer, Answer]:
    """The /code/work answer, and the one that has the warnings: the same, or the event feed's
    while the daemon has no /code/work. The feed is no stand-in for one that failed."""
    work = await reads.maybe("/code/work", if_missing=NONE)
    if work is not NONE:
        return work, work
    feed = await reads.maybe("/events/list", kinds=list(WARNING_KINDS), limit=WARNING_EVENTS_LIMIT)
    return work, feed


async def _shared_files(reads: RoomReads, view: dict[str, Any]) -> Answer:
    """/files/list, which the daemon refuses for a room we are out of."""
    if view.get("index_status") in CLOSED:
        return NO_FILES
    return await reads.maybe("/files/list")


def _opt_in(reply: dict[str, Any] | None) -> dict[str, Any] | None:
    return reply and report_opt_in(reply["opt_in"], reply["report"])


async def code_part(reads: RoomReads) -> dict[str, Any]:
    """CodePart. `work` null and not in `unchecked`: the daemon has no /code/work yet."""
    view = await reads.view()
    repos, (work, warned), listing = await together(
        reads.get("/code/repos/list"), _work_and_warnings(reads), _shared_files(reads, view)
    )
    names = names_of(view)

    def warnings(reply: dict[str, Any] | None) -> list[dict[str, Any]]:
        if reply and "events" in reply:
            # The feed is oldest first. Its own order, not the senders' clocks.
            return shaped(reply, "events", warning_of_event, names)[::-1]
        return shaped(reply, "warnings", code_warning, names)

    def shared_files(reply: dict[str, Any] | None) -> list[dict[str, Any]]:
        files = shaped(reply, "rows", room_file, names)
        return [row for row in files if row["path"].startswith(SHARED_PREFIX)]

    return page_json(
        repos=shaped(repos, "repos", linked_repo),
        work=checked(lambda r: r and code_work(r, names), work),
        warnings=checked(warnings, warned),
        sharedFiles=checked(shared_files, listing),
    )


async def shares_part(reads: RoomReads) -> dict[str, Any]:
    """The file shares waiting on our answer."""
    return {"shares": shaped(await reads.get("/code/share/pending"), "pending", waiting_share)}
