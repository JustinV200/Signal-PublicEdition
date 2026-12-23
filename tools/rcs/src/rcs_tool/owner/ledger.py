"""The sent-ids ledger, .state/sent_ids.jsonl: every rcs send, to the owner channel or anyone.

Each send appends a `pending` record (key, conversation id, text hash) *before*
gmcli runs, then `sent` with the echoed message id, or `failed`. The router
refuses rows whose id is in it, holds owner rows while a send is pending, and
refuses rows matching a failed send's text hash (DESIGN.md 9.1). A pending
record with no answer after `owner.pending_echo_timeout_s` counts as failed;
failed hashes stay refused for `owner.failed_hash_ttl_h`. The ledger also
holds the reply cap's count, so the check and the reservation are one step:
replies (OWNER_REPLY: the daemon's answers and rcs_notify reply=True) count
toward `owner.max_replies_per_hour`; plain notify texts (NOTIFY) have their own
caps in notify.json; texts to other people (SEND, rcs_send) count toward
`send.max_per_hour` and `send.max_per_conversation_per_hour` (reserve_people_send).
Every read and write is under .state/rcs.lock (DESIGN.md 10). Records carry
no message text.
"""

import hashlib
import json
import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from signal_jsonstate import StateFileError, state_lock, write_text_atomic

from rcs_tool.config import OwnerSettings, SendSettings, StatePaths

log = logging.getLogger(__name__)

PENDING, SENT, FAILED = "pending", "sent", "failed"
OWNER_REPLY, NOTIFY, SEND = "owner_reply", "notify", "send"
CAP_WINDOW = timedelta(hours=1)
# Compacting keeps a week, far past the TTL and the watcher's lag behind a send.
COMPACT_AFTER_LINES = 2000
RETAIN = timedelta(days=7)
KEY_BYTES = 8


@dataclass(frozen=True)
class LedgerView:
    """What the router needs from the ledger at one moment.

    Attributes:
        sent_ids: Message ids of echoed sends.
        pending_hashes: Text hashes of sends still waiting for their echo.
        failed_hashes: Text hashes of failed or timed-out sends, within the TTL.
    """

    sent_ids: frozenset[str]
    pending_hashes: frozenset[str]
    failed_hashes: frozenset[str]


def text_hash(text: str) -> str:
    """The ledger's hash of a text, trimmed, so an echoed body matches what was sent."""
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def reserve_send(
    paths: StatePaths,
    owner: OwnerSettings,
    conversation_id: str,
    text: str,
    now: datetime,
    kind: str = OWNER_REPLY,
) -> str | None:
    """Write a `pending` record for a send about to happen, unless the hourly cap is used up.

    Args:
        kind: OWNER_REPLY (checked against the reply cap) or NOTIFY (not checked here).

    Returns:
        The record's key, or None when an OWNER_REPLY meets `owner.max_replies_per_hour`.

    Raises:
        StateFileError: The lock or the ledger file failed.
    """

    def is_capped(records: list[dict]) -> bool:
        return kind == OWNER_REPLY and _recent_replies(records, now) >= owner.max_replies_per_hour

    return _reserve(paths, conversation_id, text, now, kind, is_capped)


def reserve_people_send(
    paths: StatePaths, caps: SendSettings, conversation_id: str, text: str, now: datetime
) -> str | None:
    """Write a SEND `pending` record for a text to someone else, unless a send cap is used up.

    Every reserved SEND counts for the hour, sent or failed, so retries can't dodge the caps.

    Returns:
        The record's key, or None when `send.max_per_hour` or
        `send.max_per_conversation_per_hour` is reached.

    Raises:
        StateFileError: The lock or the ledger file failed.
    """

    def is_capped(records: list[dict]) -> bool:
        sends = [r for r in records if r.get("event") == PENDING and r.get("kind") == SEND]
        recent = [r for r in sends if _is_recent(r, now)]
        here = [r for r in recent if r.get("conversation_id") == conversation_id]
        return len(recent) >= caps.max_per_hour or len(here) >= caps.max_per_conversation_per_hour

    return _reserve(paths, conversation_id, text, now, SEND, is_capped)


def _reserve(
    paths: StatePaths,
    conversation_id: str,
    text: str,
    now: datetime,
    kind: str,
    is_capped: Callable[[list[dict]], bool],
) -> str | None:
    """Under the lock: check the cap and append the `pending` record (key, or None if capped)."""
    with state_lock(paths.lock):
        records = _read(paths)
        if is_capped(records):
            return None
        if len(records) > COMPACT_AFTER_LINES:
            _compact(paths, records, now)
        key = secrets.token_hex(KEY_BYTES)
        _append(
            paths,
            {
                "event": PENDING,
                "key": key,
                "kind": kind,
                "conversation_id": conversation_id,
                "hash": text_hash(text),
                "at": now.isoformat(),
            },
        )
    return key


def record_sent(paths: StatePaths, key: str, message_id: str, now: datetime) -> None:
    """Fill in a send's echoed message id. Raises StateFileError."""
    with state_lock(paths.lock):
        _append(paths, {"event": SENT, "key": key, "message_id": message_id, "at": now.isoformat()})


def record_failed(paths: StatePaths, key: str, now: datetime) -> None:
    """Mark a send failed, so its text hash is refused for the TTL. Raises StateFileError."""
    with state_lock(paths.lock):
        _append(paths, {"event": FAILED, "key": key, "at": now.isoformat()})


def ledger_view(
    paths: StatePaths, owner: OwnerSettings, channel_id: str, now: datetime
) -> LedgerView:
    """The ledger folded into ids and hashes, with pending sends past the timeout as failed.

    Only sends to `channel_id` can be pending (DESIGN.md 9.1): a send elsewhere
    can't echo into the owner channel. A pending record whose time is unreadable
    or in the future counts as failed, so it can never hold the channel forever.

    Raises:
        StateFileError: The lock or the ledger file failed.
    """
    with state_lock(paths.lock):
        records = _read(paths)
    sent_ids, closed, failed_keys = set(), set(), set()
    for record in records:
        if record.get("event") == SENT:
            sent_ids.add(str(record.get("message_id")))
            closed.add(record.get("key"))
        elif record.get("event") == FAILED:
            failed_keys.add(record.get("key"))
    timeout = timedelta(seconds=owner.pending_echo_timeout_s)
    ttl = timedelta(hours=owner.failed_hash_ttl_h)
    pending, failed = set(), set()
    for record in records:
        if record.get("event") != PENDING or record.get("key") in closed:
            continue
        if record.get("conversation_id") != channel_id:
            continue
        age = _age(record, now)
        if age is None or age < timedelta(0):
            failed.add(str(record.get("hash")))  # no trustworthy time: refused, never held
        elif record.get("key") in failed_keys or age > timeout:
            if age <= ttl:
                failed.add(str(record.get("hash")))
        else:
            pending.add(str(record.get("hash")))
    return LedgerView(frozenset(sent_ids), frozenset(pending), frozenset(failed))


def _age(record: dict, now: datetime) -> timedelta | None:
    """How old a record is, or None when its time is missing or unreadable."""
    try:
        return now - datetime.fromisoformat(record["at"])
    except (KeyError, TypeError, ValueError):
        return None


def _recent_replies(records: list[dict], now: datetime) -> int:
    """Replies reserved in the last hour; a record without a kind counts (the strict reading)."""
    return sum(
        1
        for r in records
        if r.get("event") == PENDING
        and r.get("kind", OWNER_REPLY) not in (NOTIFY, SEND)
        and _is_recent(r, now)
    )


def _is_recent(record: dict, now: datetime) -> bool:
    """Counts toward the hourly cap; an unreadable time counts (the strict reading)."""
    age = _age(record, now)
    return age is None or age < CAP_WINDOW


def _read(paths: StatePaths) -> list[dict]:
    try:
        lines = paths.sent_ids.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as error:
        raise StateFileError(f"can't read {paths.sent_ids.name}: {error}") from error
    records = []
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            log.warning("skipped a malformed line in %s", paths.sent_ids.name)
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def _append(paths: StatePaths, record: dict) -> None:
    try:
        with paths.sent_ids.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(record) + "\n")
    except OSError as error:
        raise StateFileError(f"can't write {paths.sent_ids.name}: {error}") from error


def _compact(paths: StatePaths, records: list[dict], now: datetime) -> None:
    # Unreadable times are kept: they keep a hash refused, and they're rare.
    kept = [r for r in records if (age := _age(r, now)) is None or age <= RETAIN]
    write_text_atomic(paths.sent_ids, "".join(json.dumps(r) + "\n" for r in kept))


def ledger_signature(paths: StatePaths) -> tuple[int, int] | None:
    """The ledger file's size and change time, so the daemon notices any process's send.

    Returns:
        (size, mtime_ns), or None when there's no ledger yet.

    Raises:
        StateFileError: The file exists but can't be checked.
    """
    try:
        stat = paths.sent_ids.stat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StateFileError(f"can't check {paths.sent_ids.name}: {error}") from error
    return stat.st_size, stat.st_mtime_ns
