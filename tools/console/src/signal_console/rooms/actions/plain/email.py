"""The email typed for sync notices: checked, then saved on this PC before anything is sent.

Part of rooms/actions/plain: `create` and `join-confirm` use it.
"""

import time
from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError, bad_request
from signal_console.rooms.actions.model import Call
from signal_console.rooms.shapes import iso

MAX_EMAIL_CHARS = 254
UNSAVED_WORDS = "Couldn't save that on this PC. Nothing was sent."


def consented_email(body: Mapping[str, Any]) -> str:
    """`body["email"]` as typed, when `emailConsent` is true (RoomsError otherwise)."""
    if body.get("emailConsent") is not True:
        raise bad_request("emailConsent must be true")
    email = body.get("email")
    if not (
        isinstance(email, str)
        and len(email) <= MAX_EMAIL_CHARS
        and email.isprintable()
        and " " not in email
        and email.count("@") == 1
    ):
        raise bad_request("email must be one address")
    return email


async def save_email(call: Call, email: str) -> None:
    """Keep the address and when it was agreed to.

    Raises:
        RoomsError: It couldn't be saved; nothing has been sent yet.
    """
    try:
        await call.service.ui.update(email=email, email_consented_at=iso(time.time()))
    except OSError:  # RoomsUiState logs it; its text can hold a path
        # `refused`: the page reads daemon_error as "may have happened" and hides our words.
        raise RoomsError(502, "refused", UNSAVED_WORDS) from None
