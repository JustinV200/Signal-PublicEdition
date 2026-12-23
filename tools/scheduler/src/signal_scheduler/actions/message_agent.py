"""The message_agent action: a fired agent wait (k04), sent to that agent.

It's accepted only on an item that is the agent's own wait: owned by `agent:<id>` and
made by that same `agent:<id>`, which only the sessions daemon can write (it holds the
write token, D14; the MCP tools and the page refuse agent items). The validator checks
the owner at save; this checks both again before anything is sent. The message goes
through the daemon client's `send` op. Any outside payload (a mail, a text, a page) rides
inside the untrusted frame (untrusted.py), so it can't close the frame or start a line of
its own.
"""

import json

from signal_scheduler.actions.runner import ActionError, RunContext, RunOutcome, agent_link
from signal_scheduler.actions.untrusted import origin_args, payload_lines, seal_prompt
from signal_scheduler.items import AGENT_PREFIX

MARKER = "[Signal wait]"


def refuse_reason(item: dict) -> str | None:
    """Why this item may not message its agent, in words, or None when it may."""
    owner = f"{AGENT_PREFIX}{item['action']['agent']}"
    found_owner, maker = item.get("owner"), item.get("created_by")
    if found_owner != owner:
        return f"a wait can only message its own agent, but this one's owner is {found_owner}"
    if maker != owner:
        return f"a wait must be made by its own agent, but this one's maker is {maker}"
    return None


def compose_message(context: RunContext) -> str:
    """The message the agent gets: the marker line, its wait's words, any framed payload."""
    item = context.item
    text = json.dumps(item["action"].get("text", ""), ensure_ascii=True)
    # One line: no newline from the trigger's words.
    header = " ".join(f"{MARKER} Your wait {item['id']} fired ({context.when}).".split())
    lines = [header, f"You were waiting for: {text}", *payload_lines(context.payload)]
    return "\n".join(lines)


def run_message_agent(context: RunContext) -> RunOutcome:
    """Send the agent its fired wait.

    Raises:
        ActionError: The item isn't that agent's own wait.
        DaemonError: The sessions daemon can't be reached or refused (the agent is gone).
    """
    reason = refuse_reason(context.item)
    if reason:
        raise ActionError(f"refused: {reason}")
    agent = context.item["action"]["agent"]
    prompt = seal_prompt(compose_message(context))
    result = context.sessions.call("send", {"id": agent, "prompt": prompt, **origin_args(context)})
    queued = isinstance(result, dict) and result.get("queued")
    words = f"sent to {agent}" + (" (queued behind its current turn)" if queued else "")
    return RunOutcome(words, agent_link(agent))


RUNNERS = {"message_agent": run_message_agent}
