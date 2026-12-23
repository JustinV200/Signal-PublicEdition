"""Cut the request blocks out of an agent's answer. Pure.

Part of agent/requests/. A block is a `signal-request` fence around one line of JSON,
`{"to": <member id or key>, "text": <the job>}`. The answer is the agent's own words, so nothing
here is trusted: what it names must be a member, never us, and fit an item.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

from signal_rooms.chat import MAX_AGENT_TEXT_BYTES, MAX_REQUESTS, ChatError, text_problem

# Sessions takes at most this many characters of a request's text.
MAX_REQUEST_CHARS = 32_000
_BLOCK = re.compile(r"^```signal-request[ \t]*\r?\n(.*?)\r?\n```[ \t]*(?:\r?\n|$)", re.M | re.S)


@dataclass(frozen=True)
class Block:
    """One request the agent wrote. `to` is None when it can't be sent."""

    to: str | None
    text: str


def _block(body: str, keys: Mapping[str, str], own: str) -> Block:
    """One block's JSON as a Block; anything unreadable is sent to nobody."""
    try:
        data = json.loads(body)
        to, text = data["to"], data["text"]
        text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
        if text_problem(text, MAX_AGENT_TEXT_BYTES) or len(text) > MAX_REQUEST_CHARS:
            raise ChatError("can't be sent")
        key = keys.get(to)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return Block(None, "")
    return Block(None if key == own else key, text)


def split(text: str, ids: Mapping[str, str], own: str) -> tuple[str, tuple[Block, ...]]:
    """(the answer without its blocks, the first few blocks). `ids` is member key to short id, as
    `port.ids` makes it; a block may name either."""
    keys = {short: key for key, short in ids.items()} | {key: key for key in ids}
    found = [_block(body, keys, own) for body in _BLOCK.findall(text)[:MAX_REQUESTS]]
    return _BLOCK.sub("", text).strip(), tuple(found)
