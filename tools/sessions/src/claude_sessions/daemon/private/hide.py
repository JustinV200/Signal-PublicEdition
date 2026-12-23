"""What someone other than the owner sees of a private agent, and may do to it.

The console and the CLI-less owner ops see everything. A request that names a sender is
an agent's: it reads only that the job exists and its state, and changes nothing.
"""

from collections.abc import Mapping
from typing import Any

from claude_sessions.daemon.session import ManagedSession, SessionError

PRIVATE_WORDS = "That job is private. The owner can open it on the console."
# Of a private agent, only these reach a named sender or another program.
VIEW_KEYS = ("id", "agent", "role", "parent", "state", "is_live")
# Ops an agent may name a private agent in: they only read, and the reply is cut.
_READ_OPS = frozenset({"status", "tree", "list", "list_waits"})


def is_private(sessions: Mapping[str, ManagedSession], agent_id: str) -> bool:
    """Whether this id is a private agent's."""
    session = sessions.get(agent_id)
    return session is not None and session.record.is_private


def private_view(node: Mapping[str, Any]) -> dict[str, Any]:
    """The little of a private agent's dict that may be shown, marked private."""
    return {**{key: node[key] for key in VIEW_KEYS if key in node}, "private": True}


def without_private(tree: Mapping[str, Any]) -> dict[str, Any]:
    """The tree with no private agent in it, for readers that may pass it on."""
    managers = [node for node in tree["managers"] if not node.get("is_private")]
    return {**tree, "managers": managers}


def refuse_from_agent(context: Any, op: str, args: Mapping[str, Any]) -> None:
    """Refuse a change to a private agent asked for by an agent.

    Args:
        context: The op's context (manager and approvals).
        op: The op's name.
        args: Its checked arguments.

    Raises:
        SessionError: It names a private agent, or a call or question of one.
    """
    # A wait has no sender argument, and only an agent makes one.
    if op != "add_wait" and (args.get("sender") is None or op in _READ_OPS):
        return
    named = {value for key, value in args.items() if key != "sender" and isinstance(value, str)}
    if op == "approve" and context.approvals is not None:
        named.add(context.approvals.console.agent_of(args["id"]))
    if op == "answer_question":
        named.add(context.manager.questions.agent_of(args["id"]))
    named.discard(None)
    for session in context.manager.all_sessions():
        record = session.record
        if record.is_private and named & {record.id, record.claude_session_id}:
            raise SessionError(PRIVATE_WORDS)
