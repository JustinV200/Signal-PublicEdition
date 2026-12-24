"""Ending a named manager's old chat: what it started mustn't reach the new one, which may run
on another source (a local model's text would then reach a cloud one).
"""

from typing import TYPE_CHECKING

from claude_sessions.daemon.lifecycle import SIGNAL_STARTS, forget_reload
from claude_sessions.daemon.session import WAIT_MARKER, ManagedSession, SessionError

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

OLD_CHAT_WORDS = "It was meant for a chat the owner has ended, so it wasn't delivered."


async def end_old_chat(manager: "SessionManager", session: ManagedSession) -> None:
    """Remove the stopped agent's helpers and end its waits and reloads.

    Call it holding the agent's lock. When it returns, with no await since, no helper or wait
    is left; start_helper refuses one the old chat was still asking for once chat_count has changed.
    """
    agent_id = session.record.id
    forget_reload(agent_id)
    # Not remove_helpers, which refuses the agent any helper from then on. Looked up each time:
    # one may still have been starting.
    while helpers := manager.helpers_of(agent_id):
        await manager.remove(helpers[0].record.id)
    manager.cancel_waits(agent_id)  # Last: it doesn't wait, so none can be made after it.


def refuse_old_text(
    manager: "SessionManager", session: ManagedSession, prompt: str, chat_count: int
) -> None:
    """Refuse a named manager Signal's own messages (a helper's end, a wait) of an old chat.

    What someone else sent while the chat was started anew goes to the new one.

    Args:
        manager: The daemon's agents.
        session: The agent, its lock held.
        prompt: The message.
        chat_count: The agent's chat_count when it was sent.

    Raises:
        SessionError: It belongs to a chat that has ended.
    """
    if not session.record.named or not prompt.startswith(SIGNAL_STARTS):
        return
    # The scheduler may still fire a wait it had begun on, or couldn't delete.
    is_over = prompt.startswith(WAIT_MARKER) and not manager.expects_wait(session.record.id, prompt)
    if is_over or session.chat_count != chat_count:
        raise SessionError(OLD_CHAT_WORDS)
