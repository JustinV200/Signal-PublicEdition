"""The model menu of a named manager: the ordinary one, which also works while it is stopped."""

from typing import TYPE_CHECKING, Any

from claude_sessions.daemon.lifecycle import switch_options
from claude_sessions.daemon.lifecycle.switch_options import RESTARTS_WORDS
from claude_sessions.daemon.named.open import find_opened
from claude_sessions.daemon.named.wake import is_down, settled

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

RESTART, NEW_CHAT = "restart", "new_chat"
NEW_CHAT_WORDS = "Starts a new chat."


async def named_models(manager: "SessionManager", name: str) -> dict[str, Any]:
    """What the named manager could switch to: {usage, refused, groups} (switch_options).

    With no process there is no model to write notes, so a move that would restart it from
    them is offered as "new_chat" instead, and being stopped refuses nothing.

    Raises:
        NamedRefused, SessionError: See find_opened; or the models can't be listed.
    """
    session = find_opened(manager, name)
    await settled(session)
    menu = await switch_options(manager, session.record.id)
    if not is_down(session):
        return menu
    return {**menu, "refused": None, "groups": [_as_new_chat(group) for group in menu["groups"]]}


def _as_new_chat(group: dict[str, Any]) -> dict[str, Any]:
    options = [
        {**option, "how": NEW_CHAT, "note": _note(option["note"])}
        if option["how"] == RESTART
        else option
        for option in group["options"]
    ]
    how = NEW_CHAT if group["how"] == RESTART else group["how"]
    return {**group, "how": how, "options": options}


def _note(note: str | None) -> str:
    """The new chat's words, then the option's own (is it loaded?)."""
    own = (note or "").removeprefix(RESTARTS_WORDS).strip()
    return f"{NEW_CHAT_WORDS} {own}".strip()
