"""Public API of signal_brief.upkeep: stale waits, undoable close and merge ops, the cleanup."""

from signal_brief.upkeep.answer import answer_entry
from signal_brief.upkeep.cleanup import CleanupGroup, CleanupReport, plan_cleanup, run_cleanup
from signal_brief.upkeep.config import stale_after
from signal_brief.upkeep.legacy import legacy_family
from signal_brief.upkeep.merge import MergeGroup, merge_entries, write_merge_locked
from signal_brief.upkeep.ops import (
    MERGE_KEY_PREFIX,
    OpResult,
    close_entries,
    mark_stale,
    reopen_entry,
    revert_op,
    snooze_entries,
)
from signal_brief.upkeep.snooze import is_snoozed
from signal_brief.upkeep.stale import is_stale

__all__ = [
    "MERGE_KEY_PREFIX",
    "CleanupGroup",
    "CleanupReport",
    "MergeGroup",
    "OpResult",
    "answer_entry",
    "close_entries",
    "is_snoozed",
    "is_stale",
    "legacy_family",
    "mark_stale",
    "merge_entries",
    "plan_cleanup",
    "reopen_entry",
    "revert_op",
    "run_cleanup",
    "snooze_entries",
    "stale_after",
    "write_merge_locked",
]
