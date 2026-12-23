"""What an action runner gets and returns.

A runner module exports `RUNNERS: dict[str, Runner]` (kind name to runner); the daemon
finds them by discovery. A runner does its action once and returns a RunOutcome: words
for the run history ("sent to main") and, when it reached or made an agent, a link the
page turns into "Open in Home". It raises ActionSkipped when a check outside the
scheduler's own guards says no (the sessions daemon's usage guard, an unapproved command
list), which the history logs as "skipped"; and ActionError (or a client error:
DaemonError, ToolCliError) when the action fails, logged as "failed".
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_scheduler.client import DaemonClient, ToolRunner
from signal_scheduler.paths import STATE_DIR


class ActionError(RuntimeError):
    """The action couldn't be done; the message says why in words."""


class ActionSkipped(RuntimeError):
    """The action wasn't done on purpose; the message is the skip reason in words."""


@dataclass(frozen=True)
class RunOutcome:
    """What a run did.

    Attributes:
        words: For the history ("sent to main").
        link: {"kind": "agent", "id", "name"} for the agent it reached or started,
            {"kind": "brief", "id"} for a brief entry it wrote, or None.
        is_running: True when the action goes on in the background and its end comes
            later through RunContext.report_end (so a chain waits for that).
    """

    words: str
    link: dict | None = None
    is_running: bool = False


def agent_link(agent_id: str, name: str | None = None) -> dict:
    """A history link to an agent, with its name when known."""
    return {"kind": "agent", "id": agent_id, **({"name": name} if name else {})}


@dataclass(frozen=True)
class RunContext:
    """One run of one item.

    Attributes:
        item: The stored item (or a test run's unsaved one, with id "test").
        when: Its trigger in words ("Weekdays at 8:00 AM").
        requested_by: Who asked for a Run now or test run ("page", "main",
            "agent:<id>"), or None for a run its trigger fired.
        sessions: The sessions daemon's client.
        run_tool: Runs other tools' CLIs.
        state_dir: The scheduler's .state folder (the approved commands hash).
        config_file: The config file holding `[commands]`; None means the default.
        payload: Outside text the trigger carried (a mail, a text, a page), if any; it
            only ever reaches an agent inside an untrusted frame.
        title: The fired event's short title in Signal's words ("Manager Docs
            finished"), or None; the notify action sends it sanitized.
        report_end: For an action that keeps running in the background (a tool
            command): call it once, from any thread, with ("ran" | "failed", words)
            when it ends, and return a RunOutcome with is_running set. None for a
            test run, which reports nothing later.
        is_unchecked: The payload couldn't be checked for room-marked text, so whoever
            gets it is told it is room text from an unknown room.
    """

    item: dict
    when: str
    requested_by: str | None
    sessions: DaemonClient
    run_tool: ToolRunner
    state_dir: Path = STATE_DIR
    config_file: Path | None = None
    payload: str | None = None
    title: str | None = None
    report_end: Callable[[str, str], None] | None = None
    is_unchecked: bool = False


Runner = Callable[[RunContext], RunOutcome]
