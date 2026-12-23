"""Sends the owner's answer to the agent that logged the wait, through the sessions daemon."""

import logging
from typing import NamedTuple

from signal_brief import Entry
from signal_untrusted import safe_json

from signal_console.agents import (
    MARKER,
    PHONE_VIA,
    DaemonClient,
    DaemonError,
    DaemonNotRunning,
    DaemonRefused,
)

log = logging.getLogger(__name__)


class DeliveryResult(NamedTuple):
    """outcome: "sent", "agent_gone" or "daemon_down"; queued: sent while the agent was mid-turn."""

    outcome: str
    queued: bool


def answer_prompt(entry: Entry, owner: str, via: str | None) -> str:
    """The message the logging agent reads, for the closed entry `entry`.

    Example: `[Signal console] Alex answered your brief wait W12 (key "jobs:send"): "yes".
    It's closed in the brief as answered.` An option picked from an untrusted wait says so.
    The title and detail never go in: they may be outside text. The key and answer can hold
    outside text too, so they go in through safe_json.
    """
    marker = f"[Signal console, {via}]" if via == PHONE_VIA else MARKER
    content = entry.content
    value = safe_json(content.answer)
    outside = content.untrusted and content.ask is not None and content.ask["type"] == "choice"
    note = " (an option from outside text)" if outside else ""
    return (
        f"{marker} {owner} answered your brief wait {entry.ref} (key {safe_json(entry.key)}): "
        f"{value}{note}. It's closed in the brief as answered."
    )


async def deliver(daemon: DaemonClient, entry: Entry, prompt: str) -> DeliveryResult:
    """Send `prompt` to the entry's logger without starting the daemon.

    The answer goes to the agent that logged the wait, or to nobody. Never to Main in its
    place: the wait's text may be a marked agent's, and Main would read it unmarked. A
    fallback would first need the mark saved when the wait is logged.

    A refusal (agent unknown, stopped or not live) or a socket error (OSError) reads as
    "agent_gone", as does any other daemon failure (logged); the caller keeps the answer either way.
    """
    logger = entry.content.logger
    try:
        reply = await daemon.call("send", {"id": logger, "prompt": prompt}, start_if_down=False)
    except DaemonNotRunning:
        return DeliveryResult("daemon_down", False)
    except (DaemonRefused, OSError):
        return DeliveryResult("agent_gone", False)
    except DaemonError as error:
        log.warning("couldn't send a brief answer to %s: %s", logger, error.public_text())
        return DeliveryResult("agent_gone", False)
    return DeliveryResult("sent", isinstance(reply, dict) and bool(reply.get("queued")))
