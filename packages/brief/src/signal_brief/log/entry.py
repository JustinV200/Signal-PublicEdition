"""One brief entry as a producer hands it in (NewEntry) and as logged (Entry).

`kind` picks the brief section, in this order: waiting (until resolved), decision
(needs an undo), heads_up (failures and alerts), new (messages and mail), done.
Each kind has a ref letter; a key's first line gets that letter and the letter's
next count (like D7), which every later line for the key keeps.

A line also carries how it was closed: `reason` (resolved, superseded, duplicate or
an explicit stale mark) and `op`, the id of the batch that wrote it, so one undo
can reopen a whole batch. Lines written before these fields existed still read.
"""

import hashlib
import json
import re
import secrets
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime
from typing import Any

from signal_brief.log.ask import LOGGER_PATTERN, MAX_LONG_ANSWER_CHARS, AskSpec, is_valid_ask
from signal_brief.text import KEY_PATTERN
from signal_brief.times import from_iso, to_iso

# Section order, and each kind's ref letter ("F" for done, so "D" stays decision).
KIND_LETTERS: dict[str, str] = {
    "waiting": "W",
    "decision": "D",
    "heads_up": "H",
    "new": "N",
    "done": "F",
}
KINDS: tuple[str, ...] = tuple(KIND_LETTERS)
# Highest first; ranking sorts by this index.
PRIORITIES: tuple[str, ...] = ("urgent", "high", "normal", "low")
DIGEST_CHARS = 16
# Why a line is closed ("" for an open one); "stale" is an explicit mark on an open wait.
CLOSE_REASONS: tuple[str, ...] = ("resolved", "superseded", "duplicate")
STALE_REASON = "stale"
# A wait the owner answered: closed like a resolve, but not a reason close/tidy can set.
ANSWERED_REASON = "answered"
REASONS: tuple[str, ...] = ("", *CLOSE_REASONS, STALE_REASON, ANSWERED_REASON)
# The id shared by every line one batch wrote (a cleanup, a tidy, a supersede).
OP_PATTERN = re.compile(r"^op-[0-9a-f]{8}$")

# An undo action: the tool to call and its arguments, e.g.
# {"tool": "Bash", "args": {"command": "git revert 1a2b3c4"}}.
UndoAction = dict[str, Any]


@dataclass(frozen=True)
class NewEntry:
    """What a producer logs. Checked by validate_new_entry before it's written.

    Attributes:
        kind: One of KINDS.
        title: One line, at most 140 characters.
        key: Folds lines for one thing (last wins); "" means a new auto:<seq> key.
        detail: More text, at most 600 characters, newlines allowed.
        undo: For a decision, the action that reverses it; never on untrusted entries.
        priority: One of PRIORITIES.
        untrusted: The text came from outside (mail, invites, plan lines).
        source: Who logged it ("session", "managed", "sleepmode"...).
        family: For a recurring wait (e.g. "jobhunt:digest"): logging one closes older
            open waits in the family as superseded. "" means none.
        ask: What kind of answer a wait takes (signal_brief.log.ask); None = no inline answer.
        logger: The managed agent id that logged it ("" = not an agent, or unknown).
        answer: the owner's answer; only answer_entry sets it (producers can't).
    """

    kind: str
    title: str
    key: str = ""
    detail: str = ""
    undo: UndoAction | None = None
    priority: str = "normal"
    untrusted: bool = False
    source: str = "session"
    family: str = ""
    ask: AskSpec | None = None
    logger: str = ""
    answer: str = ""


# Fields a line may lack (lines written before they existed), with their defaults.
# They stay out of the digest while at their default, so an old line's digest holds.
# family, ask, logger and answer are the optional ones.
_OPTIONAL_CONTENT: dict[str, object] = {"family": "", "ask": None, "logger": "", "answer": ""}
_REQUIRED_FIELDS = tuple(f.name for f in fields(NewEntry) if f.name not in _OPTIONAL_CONTENT)


@dataclass(frozen=True)
class LineState:
    """How a line stands: open (the default), or closed or marked stale by an op."""

    resolved: bool = False
    reason: str = ""
    op: str = ""
    snoozed_until: datetime | None = None


OPEN = LineState()


def new_op_id() -> str:
    """A fresh op id, op-<8 hex>."""
    return f"op-{secrets.token_hex(4)}"


@dataclass(frozen=True)
class Entry:
    """One line of the log: its content (key filled in), seq, permanent ref and digest."""

    seq: int
    ref: str
    at: datetime
    content: NewEntry
    resolved: bool
    digest: str
    reason: str = ""
    op: str = ""
    snoozed_until: datetime | None = None

    @property
    def key(self) -> str:
        """The key the log folds this line under."""
        return self.content.key

    @property
    def is_closed(self) -> bool:
        """Only an unresolved wait stays open; everything else can age out of the log."""
        return self.resolved or self.content.kind != "waiting"

    @property
    def is_open_wait(self) -> bool:
        """A wait nobody has closed (it may still be stale)."""
        return self.content.kind == "waiting" and not self.resolved

    def to_line(self) -> str:
        """The entry as one JSON line (no newline)."""
        head = {"seq": self.seq, "ref": self.ref, "at": to_iso(self.at)}
        tail = {"resolved": self.resolved, "reason": self.reason, "op": self.op}
        tail["digest"] = self.digest
        if self.snoozed_until is not None:  # only when set, so old-format lines stay identical
            tail["snoozed_until"] = to_iso(self.snoozed_until)
        return json.dumps(head | asdict(self.content) | tail, ensure_ascii=False)


def entry_digest(
    content: NewEntry, resolved: bool, reason: str = "", snoozed_until: datetime | None = None
) -> str:
    """A hash of everything a reader sees, so an unchanged re-log isn't rewritten.

    Optional fields at their default and an empty reason are left out, so a line
    written before they existed keeps its digest. The reason is in the hash so an
    explicit stale mark (resolved False, reason "stale") differs from the open line;
    a snooze time is in it so a snooze line isn't skipped as unchanged.
    """
    shown = {
        k: v
        for k, v in asdict(content).items()
        if k not in _OPTIONAL_CONTENT or v != _OPTIONAL_CONTENT[k]
    }
    parts: list[object] = [shown, resolved]
    if reason:
        parts.append(reason)
    if snoozed_until is not None:
        parts.append(["snoozed", to_iso(snoozed_until)])
    encoded = json.dumps(parts, sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()[:DIGEST_CHARS]


def entry_from_payload(payload: object) -> Entry | None:
    """An Entry from one parsed log line, or None if it isn't a well-formed entry."""
    if not isinstance(payload, dict):
        return None
    at = from_iso(payload.get("at"))
    try:
        content = NewEntry(
            **{name: payload[name] for name in _REQUIRED_FIELDS},
            **{name: payload.get(name, default) for name, default in _OPTIONAL_CONTENT.items()},
        )
        seq, ref = int(payload["seq"]), str(payload["ref"])
        resolved, digest = bool(payload["resolved"]), str(payload["digest"])
        # Inside the try: a hand-edited list kind would raise TypeError here.
        if at is None or content.kind not in KIND_LETTERS or content.priority not in PRIORITIES:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    content = _clean_optional(content)
    reason, op = payload.get("reason"), payload.get("op")
    reason = reason if reason in REASONS else ""
    op = op if isinstance(op, str) and OP_PATTERN.fullmatch(op) else ""
    snoozed_until = from_iso(payload.get("snoozed_until"))
    return Entry(seq, ref, at, content, resolved, digest, reason, op, snoozed_until)


def _clean_optional(content: NewEntry) -> NewEntry:
    """`content` with each bad optional value read as its default (the line still counts)."""
    family, logger, answer = content.family, content.logger, content.answer
    if not (isinstance(family, str) and (not family or KEY_PATTERN.fullmatch(family))):
        content = replace(content, family="")
    if content.ask is not None and not is_valid_ask(content.ask):
        content = replace(content, ask=None)
    if not (isinstance(logger, str) and (not logger or LOGGER_PATTERN.fullmatch(logger))):
        content = replace(content, logger="")
    if not (isinstance(answer, str) and len(answer) <= MAX_LONG_ANSWER_CHARS):
        content = replace(content, answer="")
    return content
