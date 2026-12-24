"""What a named manager's chat leaves on its way, for the randomized test: helpers' reports and
the notes of ended waits. Each names its chat, and must only reach a process of that one.
"""

import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.helpers.report import deliver
from claude_sessions.daemon.records import new_record
from claude_sessions.daemon.session import AgentRole, ManagedSession, Work

if TYPE_CHECKING:
    from support.named_sequence import NamedSequence

_CHAT = "for chat "


def leave_report(sequence: "NamedSequence", session: ManagedSession) -> None:
    """A helper of the running chat ends; nothing, while it isn't running."""
    manager, record = sequence.manager, session.record
    if session.agent is None:
        return
    spec = LaunchSpec(Path(record.repo_path), None, "default", session_id=str(uuid.uuid4()))
    helper = new_record(spec, manager.clock())
    helper.role, helper.parent = AgentRole.HELPER, record.id
    words = f"[Signal helper {helper.id}] finished: {_CHAT}{sequence.chats[record.id]}"
    helper.work = Work(job="building", is_open=True, outcome=words)
    sequence.spawn(deliver(manager, manager.add_session(helper)))


def on_event(sequence: "NamedSequence", event: dict[str, Any]) -> None:
    """At each state of an agent, its helpers' reports are tried again, as the service does."""
    if event["type"] != "state" or sequence.store.is_dead:
        return
    for helper in sequence.manager.helpers_of(event["agent"]):
        sequence.spawn(deliver(sequence.manager, helper))


def end_wait(sequence: "NamedSequence", session: ManagedSession) -> None:
    """A wait of the chat ends, and its agent is told."""
    agent = session.record.id
    text = f"[Signal] Your wait ended. {_CHAT}{sequence.chats[agent]}"
    sequence.spawn(sequence.manager.send(agent, text))


def misdelivered(sequence: "NamedSequence") -> list[str]:
    """What reached another chat's process."""
    told = [
        (process.chat, prompt)
        for process in sequence.processes
        for prompt in process.prompts
        if prompt.startswith("[Signal") and _CHAT in prompt
    ]
    sequence.met["told"] += len(told)
    return [f"chat {chat} got: {text}" for chat, text in told if text.split(_CHAT)[1] != str(chat)]
