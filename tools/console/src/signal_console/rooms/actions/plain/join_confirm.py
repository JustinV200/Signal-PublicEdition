"""Signing a request to join, with the report ticks on screen saved first.

Part of rooms/actions/plain. Nothing is signed unless those ticks were saved, so a report can
never go out on old ticks.
"""

from typing import Any

from signal_console.rooms import RoomsError, flag_field, hex_field, list_field
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.actions.plain.email import consented_email, save_email
from signal_console.rooms.power import read_under_lock
from signal_console.rooms.shapes import join_state

TICKS = ("files", "information", "scripts")
# The stages where a confirm is what the page is asking for (Amendment 9).
OPEN_STAGES = ("summary", "confirm_again", "withdrawn")
MOVED_WORDS = "The room changed since you checked. Check again."
NO_REPORTS_WORDS = "Not available yet"


async def _join_confirm(call: Call) -> dict[str, Any]:
    signed = {
        "room": call.room,
        "summary": hex_field(call.body, "summary"),
        "email": consented_email(call.body),
        "email_consent": True,
        "trust_confirm": flag_field(call.body, "trustConfirm"),
    }
    ticked = list_field(call.body, "optIn", TICKS, len(TICKS))
    # The ticks' lock, to the end: nothing else changes them between saving and signing.
    async with call.service.locks.of(call.room or "", "/report/opt-in"):
        status = await read_under_lock(call.reads().get("/join/status"))
        if status.get("stage") not in OPEN_STAGES:  # a stale window: write nothing at all
            raise RoomsError(409, "changed_meanwhile", MOVED_WORDS)
        await save_email(call, signed["email"])
        has_reports = True
        try:  # always, `[]` included: it replaces whatever was ticked before
            await call.write("/report/opt-in", {"room": call.room, "ticked": ticked})
        except RoomsError as error:
            if error.code != "not_built":
                raise
            has_reports = False  # such a daemon shares nothing
        raw = await call.write("/join/confirm", signed)
    words = NO_REPORTS_WORDS if ticked and not has_reports else ""
    return {"join": join_state(raw), "reportWords": words}


ACTION = Action(
    "{room}/join-confirm",
    frozenset({"summary", "email", "emailConsent", "trustConfirm", "optIn"}),
    _join_confirm,
    ("list", "head", "settings"),
)
