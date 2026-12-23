"""The notify action: tell the owner by phone, voice or brief, and optionally hand main the event.

The notice is the item's own text plus, for an event, its short title ("Manager Docs
finished"), sanitized here: printable characters on one line, cut to MAX_TITLE_CHARS, so
text from outside Signal (a mail's sender) can't add lines or bulk. Sending goes through
`notify/` (the tools hold texts in quiet hours; a dropped voice note is rerouted).

With `hand_to_main`, main also gets the event in the `[Signal schedule]` frame prompt_main
uses, the payload inside the untrusted frame. The run fails only when nothing reached
anyone; a partial delivery is "ran" with each channel's words.
"""

import json
import re
import unicodedata

from signal_scheduler.actions.prompt_main import STANDING_LINE, compose_header, send_to_main
from signal_scheduler.actions.runner import ActionError, RunContext, RunOutcome
from signal_scheduler.actions.untrusted import payload_lines
from signal_scheduler.client import DaemonError
from signal_scheduler.notify import send_notice

MAX_TITLE_CHARS = 80
ELLIPSIS = "..."
HANDOFF_LINE = (
    "This notify item also hands you the event that fired it. The owner was notified with "
    "this text, as a JSON string:"
)
# `brief log` prints "Logged as <ref>." (tools/brief cli.py); notify/ prefixes the channel.
BRIEF_REF = re.compile(r"brief: Logged as (\S+)\.")


def clean_title(title: str) -> str:
    """`title` as one short printable line (control and format characters dropped)."""
    printable = "".join(
        char if not unicodedata.category(char).startswith("C") else " " for char in title
    )
    line = " ".join(printable.split())
    if len(line) <= MAX_TITLE_CHARS:
        return line
    return line[: MAX_TITLE_CHARS - len(ELLIPSIS)].rstrip() + ELLIPSIS


def compose_notice(context: RunContext) -> str:
    """The item's text, then the event's sanitized title in brackets when it has one."""
    text = context.item["action"]["text"]
    title = clean_title(context.title) if context.title else ""
    return f"{text} ({title})" if title else text


def compose_handoff(context: RunContext) -> str:
    """The message main gets: the header, the standing line, the notice, the framed event."""
    notice = json.dumps(context.item["action"]["text"], ensure_ascii=True)
    lines = [compose_header(context), STANDING_LINE, HANDOFF_LINE, notice]
    return "\n".join([*lines, *payload_lines(context.payload)])


def run_notify(context: RunContext) -> RunOutcome:
    """Send the notice on each channel and, with hand_to_main, hand main the event.

    Raises:
        ActionError: No channel took the notice and main wasn't reached either.
    """
    action = context.item["action"]
    deliveries = send_notice(action["channels"], compose_notice(context), context.run_tool)
    parts = [delivery.words for delivery in deliveries]
    is_sent = any(delivery.is_delivered for delivery in deliveries)
    link = _brief_link(parts)
    if action.get("hand_to_main"):
        try:
            handed = send_to_main(context, compose_handoff(context))
        except (DaemonError, ActionError) as error:
            parts.append(f"main: not reached ({error})")
        else:
            parts.append(handed.words)
            link, is_sent = handed.link, True
    words = "; ".join(parts)
    if not is_sent:
        raise ActionError(f"nothing was sent: {words}")
    return RunOutcome(words, link)


def _brief_link(words: list[str]) -> dict | None:
    """A link to the brief entry the notice made, if the brief channel took it."""
    for part in words:
        found = BRIEF_REF.fullmatch(part)
        if found:
            return {"kind": "brief", "id": found.group(1)}
    return None


RUNNERS = {"notify": run_notify}
