"""One ask's prompt: read the room, add a room skill if the ask calls one.

Part of agent/. Returns either the text to start a run with, or fixed words that answer the ask
without one. Never an exception's text.
"""

import logging
from dataclasses import replace

from signal_rooms.agent.port import RoomPort, ids
from signal_rooms.agent.prompt import (
    ASK_TOO_LONG,
    Result,
    RunContext,
    RunText,
    ask_too_long,
    run_text,
    skill_call,
)
from signal_rooms.agent.rules import Facts, run_policy
from signal_rooms.chat import Message
from signal_rooms.daemon.service import ServiceError
from signal_rooms.log.rules import MODE_LEVELS, effective_mode
from signal_rooms.skills import SkillRefused, skill_block
from signal_rooms.store import StoreError

logger = logging.getLogger(__name__)

SKILL_NEEDS_FULL = "Room skills need Full trust."
SKILL_NOT_APPROVED = "{} hasn't approved this skill on the machine that runs this ask."
SKILL_CHANGED = "This skill changed since {} approved it."
SKILL_BROKEN = "This skill can't run now."
# Sessions caps a thread at 98,000 characters.
MAX_TEXT_CHARS = 98_000
# A second run's (draft, request results).
Followup = tuple[str, tuple[Result, ...]]


def _trusted(mode: str | None) -> bool:
    return MODE_LEVELS.get(mode, 0) >= MODE_LEVELS["secure"]


def _context(port: RoomPort, facts: Facts, ask: Message) -> RunContext:
    members, thread, chat = port.members(), port.agent_thread(), port.chat()
    notes = port.notes()
    keys = [m.key for m in members] + [m.author for m in (ask, *thread, *chat)]
    keys += [key for note in notes for key in note.sources]
    can_ask = _trusted(run_policy(facts, ask.author).mode) and any(
        m.key != facts.own_key and m.online and _trusted(effective_mode(facts.state, m.key))
        for m in members
    )
    names = ids([*keys, facts.own_key])
    return RunContext(ask, members, names, thread, chat, facts.now, notes, can_ask)


def build(
    port: RoomPort, facts: Facts, ask: Message, followup: Followup | None = None
) -> RunText | str:
    """The run's text for `ask` (with `followup`, its second run's), or the words that answer it
    without a run."""

    def context() -> RunContext:
        built = _context(port, facts, ask)
        if followup is None:
            return built
        return replace(built, can_ask=False, draft=followup[0], results=followup[1])

    if ask_too_long(ask.text):
        return ASK_TOO_LONG
    call = skill_call(ask.text)
    if call is None:
        return run_text(context())
    if run_policy(facts, ask.author).mode != "full_trust":
        return SKILL_NEEDS_FULL
    name, arguments = call
    try:
        block = skill_block(port.skill(name), arguments)
    except SkillRefused as error:
        if error.code == "no_skill":  # it wasn't a skill call after all
            return run_text(context())
        own = ids([facts.own_key])[facts.own_key]
        words = {"not_approved": SKILL_NOT_APPROVED, "changed": SKILL_CHANGED}
        return words.get(error.code, SKILL_BROKEN).format(own)
    except (StoreError, OSError, ServiceError) as error:
        logger.warning("agent: can't run a room skill: %s", error)
        return SKILL_BROKEN
    run = run_text(context(), MAX_TEXT_CHARS - len(block) - 1)
    return RunText(f"{block}\n{run.text}", run.thread_pct)
