"""The agent triggers: an agent finishes, an agent needs approval (sessions daemon events).

Shapes:
  {"kind": "agent_finished", "agent": "any_manager" | "main" | "<agent id>"}
  {"kind": "agent_approval", "agent": "any_manager" | "main" | "<agent id>"}

Both arrive as they happen: sessions_feed.py turns the sessions daemon's stream into
"agent_finished" and "agent_approval" events, each with the agent's id, role and name and
a `key` naming that one turn or approval. What the event carries (the agent's name, the
tool and its description) is the payload, so it only reaches an agent framed untrusted.
self_feeding_error() refuses at save a trigger whose action wakes the agent it watches.
"""

import json
import re

from signal_scheduler.checks import CheckContext, Errors, check_known_keys
from signal_scheduler.triggers.checked import SUBSCRIBED
from signal_scheduler.triggers.event import Fired
from signal_scheduler.triggers.kind import TriggerKind

ANY_MANAGER, MAIN = "any_manager", "main"
# Adopted sessions sit with the managers in the agent tree.
MANAGER_ROLES = frozenset({"manager", "adopted"})
AGENT_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
FINISHED, APPROVAL = "agent_finished", "agent_approval"


# Actions that wake main, and words for the agent each action wakes.
MAIN_ACTIONS = frozenset({"prompt_main", "run_skill"})
FEEDS_ITSELF = (
    "This would feed itself: the action wakes the agent this trigger watches, so each "
    "run would fire it again. Watch another agent, or pick another action."
)


def self_feeding_error(trigger: dict, action: dict) -> str | None:
    """Words refusing an agent trigger whose action wakes the very agent it watches
    ("when main finishes, prompt main"), else None (also for any other trigger).

    Args:
        trigger: An item's trigger (maybe not valid). action: its action, valid.
    """
    if trigger.get("kind") not in (FINISHED, APPROVAL):
        return None
    watched, kind = trigger.get("agent"), action["kind"]
    wakes_main = kind in MAIN_ACTIONS or (kind == "notify" and action.get("hand_to_main"))
    loops = (
        (watched == MAIN and wakes_main)
        or (watched == ANY_MANAGER and kind == "start_manager")
        or (kind == "message_agent" and watched == action["agent"])
    )
    return FEEDS_ITSELF if loops else None


def _validate(spec: dict, ctx: CheckContext) -> Errors:
    errors = check_known_keys(spec, {"kind", "agent"})
    agent = spec.get("agent")
    is_agent = isinstance(agent, str) and bool(AGENT_ID_PATTERN.fullmatch(agent))
    if agent not in (ANY_MANAGER, MAIN) and not is_agent:
        errors["agent"] = f'Use "{ANY_MANAGER}", "{MAIN}" or an agent\'s id.'
    return errors


def _who(spec: dict) -> str:
    agent = spec["agent"]
    return {ANY_MANAGER: "any manager", MAIN: "Main"}.get(agent, f"agent {agent}")


def _concerns(spec: dict, event: dict) -> bool:
    """True when the event's agent is the one the spec names."""
    agent = spec["agent"]
    if agent == ANY_MANAGER:
        return event.get("role") in MANAGER_ROLES
    if agent == MAIN:
        return event.get("role") == MAIN
    return event.get("agent") == agent


def _label(event: dict) -> str:
    """The agent in words: "Main" or "Manager <name>"."""
    if event.get("role") == MAIN:
        return "Main"
    return f"Manager {event.get('name') or event.get('agent')}"


def _fired(event: dict, title: str, fields: tuple[str, ...]) -> Fired:
    payload = json.dumps({field: event.get(field) for field in fields}, ensure_ascii=True)
    return Fired(key=str(event["key"]), title=title, payload=payload)


def _match_finished(spec: dict, event: dict) -> Fired | None:
    if event.get("type") != FINISHED or not _concerns(spec, event):
        return None
    words = "stopped with an error" if event.get("state") == "error" else "finished"
    fields = ("agent", "role", "name", "state", "error")
    return _fired(event, f"{_label(event)} {words}", fields)


def _match_approval(spec: dict, event: dict) -> Fired | None:
    if event.get("type") != APPROVAL or not _concerns(spec, event):
        return None
    fields = ("agent", "role", "name", "repo", "tool", "description")
    return _fired(event, f"{_label(event)} needs approval", fields)


KINDS = {
    FINISHED: TriggerKind(
        name=FINISHED,
        validate=_validate,
        describe=lambda spec: f"When {_who(spec)} finishes",
        checked=lambda spec: SUBSCRIBED,
        match=_match_finished,
    ),
    APPROVAL: TriggerKind(
        name=APPROVAL,
        validate=_validate,
        describe=lambda spec: f"When {_who(spec)} needs approval",
        checked=lambda spec: SUBSCRIBED,
        match=_match_approval,
    ),
}
