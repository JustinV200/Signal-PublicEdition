"""Which rules are in force: the config file's, held back to the approved record.

A file whose rules loosen the record (an agent's hand edit) is ignored: the
record's rules apply until the owner allows the change on the Browser page.
Used by the server at start (adopt=True), `--check` and the rules CLI.
"""

import logging
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from signal_jsonstate import state_lock

from browser_tool.config import ConfigError, Settings, settings_from_dict
from browser_tool.policy import HostPolicy
from browser_tool.rules.diff import Change, diff_rules, is_loosening
from browser_tool.rules.model import (
    STRICT_RULES,
    Rules,
    RulesError,
    rules_from_json,
    rules_from_settings,
    rules_to_json,
    with_rules,
)
from browser_tool.rules.profiles import (
    DESKTOP_PROFILE,
    NOT_SET_UP_WORDS,
    RulesFiles,
    profile_for_path,
)
from browser_tool.rules.record import (
    HOW_FIRST_START,
    RecordState,
    read_record,
    read_record_time,
    write_record,
)

logger = logging.getLogger(__name__)

DEFAULT_FILES = RulesFiles()
APPROVED, NO_RECORD, UNREADABLE, UNGOVERNED = "approved", "none", "unreadable", "ungoverned"


def _local_now() -> datetime:
    return datetime.now().astimezone()


def in_force(file_rules: Rules, record: Rules | RecordState) -> Rules:
    """The rules that apply: the file's unless it loosens the record, else the record's.

    A missing record trusts the file; an unreadable one is measured against
    STRICT_RULES plus the file's own deny entries and ask patterns (and so is
    replaced by them when the file is looser). Those two fields only ever add
    restrictions, so carrying them can't loosen STRICT_RULES.
    """
    if record is RecordState.MISSING:
        return file_rules
    if record is RecordState.UNREADABLE:
        baseline = replace(STRICT_RULES, deny=file_rules.deny, patterns=file_rules.patterns)
    else:
        baseline = record
    return baseline if is_loosening(diff_rules(baseline, file_rules)) else file_rules


@dataclass(frozen=True)
class Governed:
    """Settings with the in-force rules applied, how the record stands, and what is held back."""

    settings: Settings
    approval: str
    pending: tuple[Change, ...]


def _approval_of(record: Rules | RecordState) -> str:
    if record is RecordState.MISSING:
        return NO_RECORD
    return UNREADABLE if record is RecordState.UNREADABLE else APPROVED


def governed_settings(
    settings: Settings,
    config_path: Path | None,
    *,
    adopt: bool,
    files: RulesFiles = DEFAULT_FILES,
    now: Callable[[], datetime] = _local_now,
) -> Governed:
    """Apply the approved-rules record to `settings`.

    Args:
        settings: Loaded from `config_path`.
        config_path: The `--config` value (None is the desktop file).
        adopt: With no record yet, write one from the file (trust on first use);
            only the server start passes True.
        files: Where files and records live.
        now: The clock, for the record's stamp.

    Returns:
        The settings to run with. Any other config path is returned unchanged.
    """
    profile = profile_for_path(config_path, files)
    if profile is None:
        return Governed(settings, UNGOVERNED, ())
    file_rules = rules_from_settings(settings)
    record = read_record(profile, files)
    if record is RecordState.MISSING and adopt:
        record = _adopt(profile, file_rules, files, now)
    forced = in_force(file_rules, record)
    if forced == file_rules:
        return Governed(settings, _approval_of(record), ())
    pending = diff_rules(forced, file_rules)
    if is_loosening(pending):
        logger.warning(
            "%s has changes that let the browser do more and aren't allowed yet; "
            "using the last allowed rules. Allow or undo them on the Browser page.",
            files.config_path(profile).name,
        )
    return Governed(with_rules(settings, forced), _approval_of(record), pending)


def _adopt(
    profile: str, file_rules: Rules, files: RulesFiles, now: Callable[[], datetime]
) -> Rules | RecordState:
    """Write the first record from the file, unless another process just did.

    A file whose rules the strict reader would refuse (a timeout of 5, an origin with a
    path) gets no record, or the record would read back as unreadable: its rules just
    apply as they did before this feature.
    """
    try:
        rules_from_json(rules_to_json(file_rules))
    except RulesError:
        logger.warning("%s's rules aren't in canonical form; no record written", profile)
        return RecordState.MISSING
    with state_lock(files.lock_path()):
        record = read_record(profile, files)
        if record is RecordState.MISSING:
            write_record(profile, file_rules, HOW_FIRST_START, now(), files)
            return file_rules
    return record


@dataclass(frozen=True)
class RulesState:
    """Everything `show` and `apply` need about one profile; built without writing."""

    profile: str
    path: Path
    exists: bool
    text: str | None
    settings: Settings | None
    problem: str | None
    file_rules: Rules | None
    record: Rules | RecordState
    rules: Rules | None
    approval: str
    approved_at: str | None

    @property
    def editable(self) -> bool:
        """True when the file loaded cleanly (or is a desktop file still to be created)."""
        return self.problem is None


def _load_file(path: Path) -> tuple[str | None, Settings | None, str | None]:
    """(text, settings, problem) for a config file; problem is words when it can't be used."""
    try:
        text = path.read_text(encoding="utf-8")
        settings = settings_from_dict(tomllib.loads(text), source=str(path))
        HostPolicy.from_strings(settings.policy.allow, settings.policy.deny)
    except (OSError, tomllib.TOMLDecodeError, ConfigError, ValueError, RecursionError) as error:
        return None, None, " ".join(str(error).split())
    return text, settings, None


def read_state(profile: str, files: RulesFiles = DEFAULT_FILES) -> RulesState:
    """Read a profile's file and record; never writes."""
    path = files.config_path(profile)
    record = read_record(profile, files)
    approval, approved_at = _approval_of(record), read_record_time(profile, files)
    exists = path.is_file()
    if not exists and profile != DESKTOP_PROFILE:
        return RulesState(
            profile, path, False, None, None, NOT_SET_UP_WORDS[profile],
            None, record, None, approval, approved_at,
        )  # fmt: skip
    # A missing desktop file starts from the code defaults (apply creates it from the example).
    text, settings, problem = _load_file(path) if exists else (None, Settings(), None)
    if settings is None:
        return RulesState(
            profile, path, exists, None, None, problem, None, record, None, approval, approved_at
        )
    file_rules = rules_from_settings(settings)
    forced = in_force(file_rules, record)
    return RulesState(
        profile,
        path,
        exists,
        text,
        settings,
        None,
        file_rules,
        record,
        forced,
        approval,
        approved_at,
    )
