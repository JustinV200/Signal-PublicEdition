"""Apply a proposed rule set: ask the owner when it loosens anything, then write.

The security boundary of the rules editor. Nothing is written unless every change is
stricter or neutral, or `ask` (the owner's Allow in a desktop dialog) said yes. The
dialog shows every change, and the write happens under a lock only if the rules in
force, the file and the record are still exactly what the dialog was computed from.
TOML first, then the record: a crash between them leaves a file looser than the
record, which the server ignores (fail closed).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from signal_jsonstate import StateFileError, state_lock, write_text_atomic

from browser_tool.rules import (
    DIALOG_TITLE,
    HOW_DIALOG,
    HOW_STRICTER,
    MAX_DIALOG_CHARS,
    PROFILES,
    Rules,
    RulesError,
    RulesFiles,
    RulesState,
    dialog_text,
    diff_rules,
    is_loosening,
    read_state,
    rules_from_json,
    rules_hash,
    write_record,
)
from browser_tool.rules.writer.errors import RulesWriteError
from browser_tool.rules.writer.toml_edit import replace_rules

AskOwner = Callable[[str, str], bool]

STALE_WORDS = (
    "Changed somewhere else since this page read it: nothing saved. "
    "Read it again and redo your change."
)
STALE_WHILE_ASKING_WORDS = "Changed somewhere else while the dialog was open: nothing saved."
TOO_LONG_WORDS = "Too many changes to show in one dialog: save fewer at a time."
DENIED_WORDS = "Not saved: the desktop dialog wasn't allowed."
NOTHING_WORDS = "Nothing to save."
ALLOWED_WORDS = "Allowed on the desktop and saved."
STRICTER_WORDS = "Saved. Every change was stricter, so no dialog was needed."


@dataclass(frozen=True)
class ApplyRequest:
    """What `browser-rules apply` was asked: the profile, the raw proposal and its base hash."""

    profile: str
    raw_rules: object
    base_hash: str


@dataclass(frozen=True)
class ApplyResult:
    """The outcome in the `apply` JSON shape: ok, or a `reason` with words (and field errors)."""

    ok: bool
    words: str
    asked: bool = False
    changed: bool = False
    reason: str | None = None
    errors: dict[str, str] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        """The JSON object `browser-rules apply` prints."""
        if self.ok:
            return {"ok": True, "asked": self.asked, "changed": self.changed, "words": self.words}
        body: dict[str, Any] = {"ok": False, "reason": self.reason, "words": self.words}
        if self.errors:
            body["errors"] = self.errors
        return body


def _refused(reason: str, words: str, errors: dict[str, str] | None = None) -> ApplyResult:
    return ApplyResult(False, words, reason=reason, errors=errors or {})


def _unchanged_since(then: RulesState, now: RulesState) -> bool:
    """True when what the dialog was computed from still stands (rules, file and record)."""
    return (
        now.editable
        and rules_hash(now.rules) == rules_hash(then.rules)
        and now.text == then.text
        and now.record == then.record
    )


def _base_text(state: RulesState, files: RulesFiles) -> str:
    """The text to edit: the file, or for a missing desktop file the example's (comments too)."""
    if state.text is not None:
        return state.text
    return files.example_path().read_text(encoding="utf-8")


def _write(state: RulesState, proposed: Rules, how: str, files: RulesFiles, now: datetime) -> None:
    text = replace_rules(_base_text(state, files), proposed, state.path.name)
    write_text_atomic(state.path, text)
    write_record(state.profile, proposed, how, now, files)


def apply_rules(
    request: ApplyRequest,
    ask: AskOwner,
    files: RulesFiles,
    now: Callable[[], datetime],
) -> ApplyResult:
    """Validate, ask when needed, and write the proposal.

    Args:
        request: The profile, the raw proposed rules and the hash of the rules the
            proposer read (from `show`).
        ask: Shows the owner a title and message and returns True only on Allow.
        files: Where the config files and records live.
        now: The clock, for the record's stamp.

    Returns:
        An ApplyResult; it never raises for a refusal or a failed write.
    """
    if request.profile not in PROFILES:
        return _refused("not_editable", "Unknown profile.")
    try:
        proposed = rules_from_json(request.raw_rules)
    except RulesError as error:
        return _refused("invalid", f"Not saved: {error}", error.errors)
    state = read_state(request.profile, files)
    if not state.editable:
        return _refused("not_editable", state.problem or "")
    if rules_hash(state.rules) != request.base_hash:
        return _refused("stale", STALE_WORDS)
    changes = diff_rules(state.rules, proposed)
    if not changes and state.file_rules == proposed:
        return ApplyResult(True, NOTHING_WORDS)
    asked = is_loosening(changes)
    if asked:
        text = dialog_text(request.profile, state.path.name, changes)
        if len(text) > MAX_DIALOG_CHARS:
            return _refused("too_long", TOO_LONG_WORDS)
        if not ask(DIALOG_TITLE, text):
            return _refused("denied", DENIED_WORDS)
    try:
        with state_lock(files.lock_path()):
            if not _unchanged_since(state, read_state(request.profile, files)):
                return _refused("stale", STALE_WHILE_ASKING_WORDS)
            _write(state, proposed, HOW_DIALOG if asked else HOW_STRICTER, files, now())
    except (OSError, StateFileError, RulesWriteError) as error:
        return _refused("write_failed", f"Not saved: {error}")
    return ApplyResult(True, ALLOWED_WORDS if asked else STRICTER_WORDS, asked=asked, changed=True)
