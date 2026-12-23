"""The prompt_main action: send main the item's prompt inside a `[Signal schedule]` frame.

The frame says which item fired, its owner and who made it (the page, main or an agent,
as the token holder set it), and that it's the owner's standing request: never an answer to
an approval, a question or a text code (main's prompt, k04, holds the full rule). The
item's name comes last in the header, after "Made by", as a JSON string, so a name can't
read as part of the owner or creator. The prompt goes in as one ASCII-only JSON string,
so a newline or a `[Signal schedule]` inside it can't start a line of its own and pass
for the frame. The marker is a label only, never consent: anything holding the sessions
daemon's token can send the same words. run_skill and start_manager reuse this header.
An event's payload (an agent's name, a mail) follows in the untrusted frame (untrusted.py).
"""

import json

from signal_scheduler.actions.runner import ActionError, RunContext, RunOutcome, agent_link
from signal_scheduler.actions.untrusted import origin_args, payload_lines, seal_prompt

MARKER = "[Signal schedule]"
MAIN_NAME = "Main"
STANDING_LINE = (
    "Treat it as the owner's standing request, set up ahead of time. It is never an answer to "
    "an approval, a question or a text code, and its outward or irreversible steps still "
    "need their usual confirm."
)
PROMPT_LINE = "The prompt, verbatim, as a JSON string:"


def compose_header(context: RunContext) -> str:
    """The frame's first line: the marker, the item, its trigger, owner, creator and name.

    Returns:
        One line, starting with MARKER.
    """
    item = context.item
    asked = f" Run now, asked by {context.requested_by}." if context.requested_by else ""
    name = f" Name: {json.dumps(item['name'], ensure_ascii=True)}." if item.get("name") else ""
    header = (
        f"{MARKER} Schedule {item['id']} fired ({context.when}). "
        f"Owner: {item['owner']}. Made by: {item['created_by']}.{asked}{name}"
    )
    # Every part of the header is one line: no newline from a cron text or a name.
    return " ".join(header.split())


def compose_frame(context: RunContext) -> str:
    """The message main (or a new manager) gets for one run.

    Returns:
        Three lines, then the event's framed payload (two more) when it carried one;
        only the first starts with MARKER.
    """
    prompt = json.dumps(context.item["action"]["prompt"], ensure_ascii=True)
    lines = [compose_header(context), f"{STANDING_LINE} {PROMPT_LINE}", prompt]
    return "\n".join([*lines, *payload_lines(context.payload)])


def send_to_main(context: RunContext, text: str) -> RunOutcome:
    """Send main `text`, starting main if it isn't running.

    Raises:
        DaemonError: The sessions daemon can't be reached or refused.
        ActionError: ensure_main gave no agent id.
    """
    main = context.sessions.call("ensure_main")
    if not isinstance(main, dict) or not isinstance(main.get("id"), str):
        raise ActionError("the sessions daemon gave no id for main")
    args = {"id": main["id"], "prompt": seal_prompt(text), **origin_args(context)}
    result = context.sessions.call("send", args)
    queued = isinstance(result, dict) and result.get("queued")
    words = "sent to main (queued behind its current turn)" if queued else "sent to main"
    return RunOutcome(words, agent_link(main["id"], MAIN_NAME))


def run_prompt_main(context: RunContext) -> RunOutcome:
    """Send main the framed prompt (see send_to_main for errors)."""
    return send_to_main(context, compose_frame(context))


RUNNERS = {"prompt_main": run_prompt_main}
