"""What an agent asks for when it waits (WaitRequest), and a refusal of it (WaitError)."""

from dataclasses import dataclass
from typing import Any

from claude_sessions.daemon.session import SessionError


class WaitError(SessionError):
    """A wait request was refused; the message says why in words.

    A SessionError, so the daemon answers it as a refusal like any other agent op's.
    """


@dataclass(frozen=True)
class WaitRequest:
    """What an agent waits for, and when to check: in_minutes or a scheduler trigger.

    Attributes:
        agent_id: The waiting agent (from the daemon, never the model).
        what: What it waits for, in words; also the message it gets when the wait fires.
        in_minutes: Check back once after this many minutes.
        trigger: A scheduler trigger object instead (a time or event trigger).
    """

    agent_id: str
    what: str
    in_minutes: int | None = None
    trigger: dict[str, Any] | None = None
