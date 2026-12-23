"""answer_item: store the owner's answer on the wait, then tell the agent that asked.

The answer is written first (it closes the wait as answered), so a delivery that fails
loses nothing: the answer stays on the wait, and a heads-up in the brief says so. A jobhunt
question has no agent to tell: `tool_answers` saves it to profile.md instead (`applied`).
"""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime

from signal_brief import BriefLogError, BriefPaths, Entry, NewEntry, answer_entry, append_entry

from signal_console.agents import DaemonClient
from signal_console.needs_you.deliver import answer_prompt, deliver
from signal_console.needs_you.tool_answers import apply_tool_answer

log = logging.getLogger(__name__)

NOTE_SOURCE = "console"
MAX_TITLE_CHARS = 140
MAX_QUOTED_CHARS = 60
MAX_SOURCE_CHARS = 32
WHY = {
    "agent_gone": "the agent that asked isn't running",
    "daemon_down": "the sessions daemon isn't running",
}


@dataclass(frozen=True)
class AnswerRequest:
    """What answer_item needs: the wait, the answer, where it came from and who answers."""

    ref: str
    value: object
    via: str | None
    now: datetime
    owner: str


@dataclass(frozen=True)
class AnswerOutcome:
    """What happened to an answer.

    Attributes:
        ref: The wait's ref.
        outcome: "sent", "agent_gone", "daemon_down", "no_agent" or "applied" (a jobhunt
            question, saved to profile.md; no heads-up note).
        agent: The logger's id, None when there was none.
        queued: Sent while the agent was mid-turn.
        note_ref: The heads-up saying the answer was kept; None if sent or the note failed.
    """

    ref: str
    outcome: str
    agent: str | None
    queued: bool
    note_ref: str | None


async def answer_item(
    paths: BriefPaths, daemon: DaemonClient, request: AnswerRequest
) -> AnswerOutcome:
    """Close the wait with the answer, deliver it to its logger and keep a note if it can't be.

    A jobhunt question's answer goes to profile.md instead (outcome "applied").

    Raises:
        ValueError: No such wait, it's closed, it takes no answer, or the answer doesn't fit.
        BriefLogError: The answer couldn't be written.
    """
    entry = await asyncio.to_thread(answer_entry, paths, request.ref, request.value, request.now)
    if await apply_tool_answer(entry):  # a jobhunt question: saved to profile.md, nobody to tell
        return AnswerOutcome(entry.ref, "applied", None, False, None)
    logger = entry.content.logger
    outcome, queued = "no_agent", False
    if logger:
        result = await deliver(daemon, entry, answer_prompt(entry, request.owner, request.via))
        outcome, queued = result.outcome, result.queued
    note_ref = None
    if outcome != "sent":
        note_ref = await asyncio.to_thread(_keep_note, paths, entry, outcome, request.now)
    return AnswerOutcome(entry.ref, outcome, logger or None, queued, note_ref)


def _keep_note(paths: BriefPaths, entry: Entry, outcome: str, now: datetime) -> str | None:
    """The heads-up that says the answer was kept, or None (logged) if it couldn't be written."""
    why = WHY.get(outcome) or f"for {entry.content.source[:MAX_SOURCE_CHARS]} to pick up"
    room = min(MAX_QUOTED_CHARS, MAX_TITLE_CHARS - len(f"Answer to {entry.ref} kept:  ({why})"))
    quoted = json.dumps(entry.content.answer, ensure_ascii=False)
    if len(quoted) > room:
        quoted = quoted[: room - 1] + "…"
    note = NewEntry(
        "heads_up",
        f"Answer to {entry.ref} kept: {quoted} ({why})",
        key=f"answer:{entry.ref.lower()}",
        untrusted=entry.content.untrusted,
        source=NOTE_SOURCE,
    )
    try:
        return append_entry(paths, note, now).ref
    except (BriefLogError, ValueError) as error:
        log.warning("couldn't log the note for the answer to %s: %s", entry.ref, error)
        return None
