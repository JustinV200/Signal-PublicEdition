"""What an event trigger hands the daemon: a fired event, a poll's inputs and its answer.

An event kind fires one of two ways (TriggerKind.match or TriggerKind.poll). Either way
it returns `Fired` events; the daemon counts a repeated `key` once, applies the item's
guards (cooldown included) and runs the action with the event's payload, which only ever
reaches an agent inside an untrusted frame.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from signal_scheduler.client import ToolRunner
from signal_scheduler.config import Settings
from signal_scheduler.paths import STATE_DIR

# A running chain (one item firing on another's run) stops after this many links.
MAX_CHAIN_LINKS = 5


class PollError(RuntimeError):
    """A poll couldn't look (the tool's CLI failed); the message says why in words."""


@dataclass(frozen=True)
class Fired:
    """One event that fires an item.

    Attributes:
        key: Names the event; a key already seen for the item counts once (the same
            mail, the same PR state, the same agent turn).
        title: A short title in Signal's own words ("Manager Docs finished"); the notify
            action sanitizes it before sending.
        payload: What the event carried, for main or an agent, as text. Treated as
            untrusted data and always framed as such; None when there's nothing.
        chain: For a chained run, the links so far (1 for the first item fired by
            another's run); 0 otherwise.
    """

    key: str
    title: str
    payload: str | None = None
    chain: int = 0


@dataclass(frozen=True)
class PollContext:
    """What a poll gets.

    Attributes:
        run_tool: Runs other tools' CLIs (answers are shared within one daemon tick).
        now: The tick's time (aware).
        memory: What this item's last poll returned as its memory ({} the first time).
        settings: The scheduler's settings.
        state_dir: The daemon's .state folder (where the allowed commands' approval lives).
    """

    run_tool: ToolRunner
    now: datetime
    memory: dict = field(default_factory=dict)
    settings: Settings = field(default_factory=Settings)
    state_dir: Path = STATE_DIR


@dataclass(frozen=True)
class Polled:
    """A poll's answer: what fired, and the memory to give the next poll (JSON-able)."""

    fired: list[Fired]
    memory: dict
