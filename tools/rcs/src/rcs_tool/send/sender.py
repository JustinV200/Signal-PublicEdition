"""PeopleSender: rcs_send and rcs_send_new, texts from agents to other people (DESIGN.md 6.3, 8).

Order of one send, each step refusing with a fixed message:
1. rcs.toml is re-read on every call, so switching sends off reaches running
   MCP servers at once; it must exist, parse, and say `send.enabled = true`
   (off by default; nothing is logged while off).
2. `owner.numbers` must be set, so the owner's own numbers can be told apart.
3. The recipient is checked against the archive (recipients.py).
4. The text must be non-empty and at most MAX_SEND_CHARS.
5. A SEND `pending` record goes into the sent-ids ledger under the hourly caps,
   before gmcli runs (the daemon sees the ledger change and restarts sync).
6. With `send.confirm` on, the owner must click Allow in the PC dialog.
7. gmcli sends (the one writable call) and waits for the echo; the ledger gets
   the echoed id, or `failed`.
From step 3 on, every attempt lands in sends.jsonl and the brief (send_log.py),
with a fixed refusal code only, never the message (it may list contacts).
"""

import logging
from collections.abc import Callable
from datetime import datetime

from signal_brief import BriefPaths
from signal_confirm import confirm
from signal_jsonstate import StateFileError

from rcs_tool.archive import ArchiveError, ArchiveReader
from rcs_tool.config import ConfigError, RcsConfig, StatePaths, load_config
from rcs_tool.engine import Engine, EngineError, send_text
from rcs_tool.owner import load_channel_id, record_failed, record_sent, reserve_people_send
from rcs_tool.send.gate import AskOwner, SendGate
from rcs_tool.send.recipients import (
    Directory,
    Recipient,
    RefusalCode,
    SendRefused,
    check_conversation,
    resolve_new,
)
from rcs_tool.send.send_log import FAILED, REFUSED, SENT, SendAttempt, log_send

log = logging.getLogger(__name__)

# One long text; gmcli and libgm split it for SMS as needed.
MAX_SEND_CHARS = 2000
DISABLED = (
    "Texting other people is off. The owner can turn it on in tools/rcs/.state/rcs.toml "
    "([send] enabled = true)."
)
BAD_CONFIG = "Not sent: tools/rcs/.state/rcs.toml can't be read (run rcs status)."
NO_OWN_NUMBERS = (
    "Not sent: rcs.toml owner.numbers (the owner's own numbers) isn't set, so rcs can't tell "
    "the owner's own conversations apart."
)
NO_ARCHIVE = "Not sent: the texts archive can't be read (run rcs status)."
NO_STATE = "Not sent: rcs's state files can't be read (run rcs status)."
EMPTY_TEXT = "Not sent: the text is empty."
TOO_LONG = f"Not sent: the text is over {MAX_SEND_CHARS} characters."
CAPPED = "Not sent: the hourly limit on texts (overall or to this conversation) is used up."
DENIED = "Not sent: the owner didn't click Allow on the PC."
SENT_MESSAGE = "Sent."


class SendFailed(SendRefused):
    """gmcli tried and failed (logged as FAILED rather than REFUSED)."""


class PeopleSender:
    """Checks, caps, logs and sends texts to people other than the owner."""

    def __init__(
        self,
        engine: Engine,
        paths: StatePaths,
        brief_paths: BriefPaths,
        ask: AskOwner = confirm,
    ) -> None:
        """Args: engine: runs gmcli; paths: rcs's state (paths.config is read per send);
        brief_paths: the brief; ask: the Allow/Deny dialog (default signal_confirm)."""
        self._engine = engine
        self._paths = paths
        self._brief_paths = brief_paths
        self._ask = ask

    def send(self, conversation_id: str, text: str, now: datetime) -> str:
        """rcs_send: text an existing conversation by id.

        Returns:
            SENT_MESSAGE.

        Raises:
            SendRefused: Any refusal or failure, with a fixed message.
        """
        return self._deliver(
            "rcs_send", lambda d: check_conversation(d, conversation_id), text, now
        )

    def send_new(self, recipient: str, text: str, now: datetime) -> str:
        """rcs_send_new: text a saved contact by name or number, in their existing 1:1.

        Returns:
            SENT_MESSAGE.

        Raises:
            SendRefused: Any refusal or failure, with a fixed message.
        """
        return self._deliver("rcs_send_new", lambda d: resolve_new(d, recipient), text, now)

    def _deliver(
        self, tool: str, resolve: Callable[[Directory], Recipient], text: str, now: datetime
    ) -> str:
        """Steps 1-7 of the module docstring."""
        config = self._live_config()
        try:
            recipient = resolve(self._directory(config))
            self._check_text(text, recipient.label)
            self._send(config, recipient, text, now)
        except SendRefused as refusal:
            result = FAILED if isinstance(refusal, SendFailed) else REFUSED
            attempt = SendAttempt(tool, refusal.label, text, result, refusal.code)
            log_send(self._paths, self._brief_paths, attempt, now)
            raise
        log_send(
            self._paths, self._brief_paths, SendAttempt(tool, recipient.label, text, SENT), now
        )
        return SENT_MESSAGE

    def _live_config(self) -> RcsConfig:
        """rcs.toml as it is now, refusing unless it exists, parses and has send on."""
        if not self._paths.config.exists():
            raise SendRefused(RefusalCode.DISABLED, DISABLED)
        try:
            config = load_config(self._paths.config)
        except ConfigError as error:
            log.warning("send refused, rcs.toml invalid: %s", error)
            raise SendRefused(RefusalCode.BAD_CONFIG, BAD_CONFIG) from None
        if not config.send.enabled:
            raise SendRefused(RefusalCode.DISABLED, DISABLED)
        return config

    def _directory(self, config: RcsConfig) -> Directory:
        """The archive's conversations and contacts, the owner channel and the owner's numbers."""
        own_numbers = config.owner.numbers
        if not own_numbers:
            raise SendRefused(RefusalCode.NO_OWN_NUMBERS, NO_OWN_NUMBERS)
        reader = ArchiveReader(self._paths.database)
        try:
            return Directory(
                reader.send_targets(),
                reader.saved_contacts(),
                own_numbers,
                load_channel_id(self._paths),
            )
        except ArchiveError as error:
            log.warning("send refused, archive unreadable: %s", error)
            raise SendRefused(RefusalCode.NO_ARCHIVE, NO_ARCHIVE) from None
        except StateFileError as error:
            log.warning("send refused, owner.json unreadable: %s", error)
            raise SendRefused(RefusalCode.NO_STATE, NO_STATE) from None

    @staticmethod
    def _check_text(text: str, label: str) -> None:
        if not text.strip():
            raise SendRefused(RefusalCode.EMPTY, EMPTY_TEXT, label)
        if len(text) > MAX_SEND_CHARS:
            raise SendRefused(RefusalCode.TOO_LONG, TOO_LONG, label)

    def _send(self, config: RcsConfig, recipient: Recipient, text: str, now: datetime) -> None:
        """Reserve under the caps, ask if configured, send, and record the outcome."""
        try:
            key = reserve_people_send(
                self._paths, config.send, recipient.conversation_id, text, now
            )
        except StateFileError as error:
            log.warning("send refused, ledger unusable: %s", error)
            raise SendRefused(RefusalCode.NO_STATE, NO_STATE, recipient.label) from None
        if key is None:
            raise SendRefused(RefusalCode.CAPPED, CAPPED, recipient.label)
        if not SendGate(config.send.confirm, self._ask).allows(recipient.label, text):
            _mark_failed(self._paths, key, now)
            raise SendRefused(RefusalCode.DENIED, DENIED, recipient.label)
        try:
            receipt = send_text(self._engine, recipient.conversation_id, text)
        except (EngineError, ValueError) as error:
            log.warning("send %s failed: %s", key, error)
            _mark_failed(self._paths, key, now)
            raise SendFailed(RefusalCode.FAILED, f"Not sent: {error}", recipient.label) from None
        try:
            record_sent(self._paths, key, receipt.message_id, now)
        except StateFileError as error:
            # Sent already; the pending record stays and times out as failed, harmlessly.
            log.warning("send %s went out but its echo id couldn't be recorded: %s", key, error)


def _mark_failed(paths: StatePaths, key: str, now: datetime) -> None:
    """Close the pending record; if even that fails, the pending timeout fails it later."""
    try:
        record_failed(paths, key, now)
    except StateFileError as error:
        log.warning("couldn't mark send %s failed: %s", key, error)
