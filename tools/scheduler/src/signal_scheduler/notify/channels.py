"""send_notice: tell the owner something by phone, voice or brief, through those tools' CLIs.

The tools do the holding (spec 7.18 Safety): `rcs notify` holds texts during quiet hours
and writes them to the brief, and the hub drops a voice note while the owner is asleep or
away, saying so (`audiohub notify` exits 1 with "dropped: the owner is asleep" or "dropped:
the owner is away"). The scheduler only reroutes a dropped voice note: away goes by phone,
asleep goes to the brief.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from signal_scheduler.client import ToolCliError, ToolResult, ToolRunner

PHONE, VOICE, BRIEF = "phone", "voice", "brief"
SOURCE = "scheduler"
# The hub's words for a note it dropped are "dropped: the owner is away" (or "asleep",
# audiohub kernel/ipc/presence.py). Only the state is matched, so a hub still running an
# older wording is understood too.
DROPPED_AWAY = re.compile(r"dropped: [^\n]* is away\b")
DROPPED_ASLEEP = re.compile(r"dropped: [^\n]* is asleep\b")
BRIEF_KIND = "heads_up"
# signal_brief's caps for an entry's title and detail.
MAX_BRIEF_TITLE_CHARS = 140
MAX_BRIEF_DETAIL_CHARS = 600

# Sends text on one channel through its tool's CLI.
Sender = Callable[[str, ToolRunner], ToolResult]


@dataclass(frozen=True)
class Delivery:
    """What happened on one channel.

    Attributes:
        channel: The channel asked for ("phone", "voice", "brief").
        is_delivered: True if it (or its reroute) was handed to a tool that took it.
        words: What happened, for the run history.
    """

    channel: str
    is_delivered: bool
    words: str


def send_notice(channels: list[str], text: str, run_tool: ToolRunner) -> list[Delivery]:
    """Send `text` on each channel, in order, rerouting a dropped voice note.

    Args:
        channels: Any of "phone", "voice" and "brief" (a validated notify action's).
        text: Signal's own words (never raw event text; callers sanitise titles). A failing
            schedule's heads-up (daemon/failures.py) also carries the item's name and error
            words from other tools; the brief sender cleans and cuts them.
        run_tool: Runs a tool's CLI.

    Returns:
        One Delivery per channel.
    """
    senders = {PHONE: _phone, BRIEF: _brief}
    deliveries = []
    for channel in channels:
        if channel == VOICE:
            deliveries.append(_voice(text, run_tool, channels))
        else:
            deliveries.append(_attempt(channel, senders[channel], text, run_tool))
    return deliveries


def _voice(text: str, run_tool: ToolRunner, channels: list[str]) -> Delivery:
    try:
        result = run_tool("audiohub", ["notify", "--source", SOURCE, "--", text])
    except ToolCliError as error:
        return Delivery(VOICE, False, f"voice: not sent ({error})")
    if result.is_ok:
        return Delivery(VOICE, True, "voice: sent to the hub")
    reroute = {DROPPED_AWAY: (PHONE, "away"), DROPPED_ASLEEP: (BRIEF, "asleep")}
    for dropped, (channel, why) in reroute.items():
        if not dropped.search(result.stderr):
            continue
        if channel in channels:
            # Already going that way: rerouting would send it twice.
            return Delivery(VOICE, True, f"voice: dropped (the owner is {why}); {channel} has it")
        sender = _phone if channel == PHONE else _brief
        moved = _attempt(channel, sender, text, run_tool)
        words = f"voice: dropped (the owner is {why}), {moved.words}"
        return Delivery(VOICE, moved.is_delivered, words)
    return Delivery(VOICE, False, f"voice: not sent ({_last_line(result.stderr)})")


def _attempt(channel: str, sender: Sender, text: str, run_tool: ToolRunner) -> Delivery:
    try:
        result = sender(text, run_tool)
    except ToolCliError as error:
        return Delivery(channel, False, f"{channel}: not sent ({error})")
    if result.is_ok:
        return Delivery(channel, True, f"{channel}: {_last_line(result.stdout) or 'sent'}")
    return Delivery(channel, False, f"{channel}: not sent ({_last_line(result.stderr)})")


def _phone(text: str, run_tool: ToolRunner) -> ToolResult:
    return run_tool("rcs", ["notify", "--source", SOURCE, "--", text])


def _brief(text: str, run_tool: ToolRunner) -> ToolResult:
    title = " ".join(_printable(text).split())[:MAX_BRIEF_TITLE_CHARS]
    args = ["log", "--source", SOURCE]
    if len(text) > len(title):
        args.append(f"--detail={_printable(text, keep_newlines=True)[:MAX_BRIEF_DETAIL_CHARS]}")
    return run_tool("brief", [*args, "--", BRIEF_KIND, title])


def _printable(text: str, keep_newlines: bool = False) -> str:
    """`text` with control and format characters (which the brief refuses) as spaces."""
    return "".join(
        char
        if (keep_newlines and char == "\n") or not unicodedata.category(char).startswith("C")
        else " "
        for char in text
    )


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else "no reason given"
