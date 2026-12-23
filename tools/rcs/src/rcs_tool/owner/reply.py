"""OwnerReplier: the one way the daemon posts into the owner channel (DESIGN.md 9.2 step 3).

`reply(text, now)` is what every owner-channel answer goes through (the owner
agent's final text, and the dispatcher's fixed replies). It:
cleans the text and strips markdown, withholds approval look-alikes, cuts it
into [agent]-marked chunks, and for each chunk reserves a ledger record under
the hourly cap *before* sending, then records the echoed id or the failure.
`post(text, now, kind)` posts one short, already-cleaned text the same way
(the marker, the ledger, the cap for replies): rcs notify's path.
It posts only to the stored owner channel. Logs and the ledger hold metadata
only, never the text (it may quote the owner's own requests).
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from signal_jsonstate import StateFileError

from rcs_tool.config import OwnerSettings, StatePaths
from rcs_tool.engine import Engine, EngineError, send_text
from rcs_tool.owner.channel import load_channel_id
from rcs_tool.owner.chunks import AGENT_MARKER, MAX_CHUNK_CHARS, chunk_reply
from rcs_tool.owner.ledger import OWNER_REPLY, record_failed, record_sent, reserve_send
from rcs_tool.owner.wording import clean_post, has_approval_wording, strip_markdown

log = logging.getLogger(__name__)

WITHHELD = "Reply withheld: it looked like an approval prompt. See the PC."
EMPTY_REPLY = "Done."
# What one post did (post's return value).
SENT, CAPPED, FAILED, NO_CHANNEL = "sent", "capped", "failed", "no_channel"


@dataclass(frozen=True)
class ReplyResult:
    """What happened to one reply.

    Attributes:
        sent: How many chunks went out.
        planned: How many chunks the reply was cut into.
        withheld: It was replaced with WITHHELD for approval wording.
    """

    sent: int
    planned: int
    withheld: bool


class OwnerReplier:
    """Posts replies to the owner channel through the ledger and the cap."""

    def __init__(self, engine: Engine, paths: StatePaths, owner: OwnerSettings) -> None:
        """Args: engine: runs gmcli; paths: owner.json and the ledger; owner: the cap."""
        self._engine = engine
        self._paths = paths
        self._owner = owner

    def reply(self, text: str, now: datetime) -> ReplyResult:
        """Post `text` to the owner channel.

        Args:
            text: The answer, possibly markdown; trusted wording from the handler.
            now: Aware current time.

        Returns:
            The result. A missing channel, the cap, or a failed send stops it early
            (logged); the ledger is still written for every attempt.

        Raises:
            StateFileError: owner.json or the ledger can't be used.
        """
        channel_id = load_channel_id(self._paths)
        plain = strip_markdown(clean_post(text)) or EMPTY_REPLY
        withheld = would_withhold(text)
        chunks = chunk_reply(WITHHELD if withheld else plain)
        if channel_id is None:
            log.warning("owner reply dropped: no owner channel is set")
            return ReplyResult(0, len(chunks), withheld)
        sent = 0
        for chunk in chunks:
            if self._send_one(channel_id, chunk, now, OWNER_REPLY) != SENT:
                break
            sent += 1
        log.info("owner reply: %d of %d chunks sent, withheld=%s", sent, len(chunks), withheld)
        return ReplyResult(sent, len(chunks), withheld)

    def post(self, text: str, now: datetime, kind: str = OWNER_REPLY) -> str:
        """Post one short text, cleaned by the caller, as a single `[agent]` text.

        Args:
            text: Plain, cleaned text that fits one text with the marker.
            now: Aware current time.
            kind: The ledger kind; OWNER_REPLY counts toward the reply cap, NOTIFY doesn't.

        Returns:
            SENT, CAPPED (the reply cap), FAILED (gmcli; logged) or NO_CHANNEL.

        Raises:
            ValueError: Empty, too long, or approval wording (callers check first).
            StateFileError: owner.json or the ledger can't be used.
        """
        marked = f"{AGENT_MARKER} {text}"
        if not text.strip() or len(marked) > MAX_CHUNK_CHARS or has_approval_wording(text):
            raise ValueError("not a postable text")
        channel_id = load_channel_id(self._paths)
        if channel_id is None:
            log.warning("owner post dropped: no owner channel is set")
            return NO_CHANNEL
        return self._send_one(channel_id, marked, now, kind)

    def _send_one(self, channel_id: str, chunk: str, now: datetime, kind: str) -> str:
        """Reserve, send and record one chunk; returns SENT, CAPPED or FAILED (logged)."""
        key = reserve_send(self._paths, self._owner, channel_id, chunk, now, kind)
        if key is None:
            log.warning("owner reply capped at %d an hour", self._owner.max_replies_per_hour)
            return CAPPED
        try:
            receipt = send_text(self._engine, channel_id, chunk)
        except (EngineError, ValueError) as error:
            log.warning("owner %s send %s failed: %s", kind, key, error)
            _record_failure(self._paths, key, now)
            return FAILED
        record_sent(self._paths, key, receipt.message_id, now)
        return SENT


def would_withhold(text: str) -> bool:
    """True when reply(text) would swap the text for WITHHELD (approval wording)."""
    # The raw text too: cleaning drops invisible characters that can hide a word break.
    return has_approval_wording(text) or has_approval_wording(strip_markdown(clean_post(text)))


def _record_failure(paths: StatePaths, key: str, now: datetime) -> None:
    """Mark the send failed; if even that fails, the pending timeout fails it later."""
    try:
        record_failed(paths, key, now)
    except StateFileError as error:
        log.warning("couldn't mark send %s failed (the timeout will): %s", key, error)
