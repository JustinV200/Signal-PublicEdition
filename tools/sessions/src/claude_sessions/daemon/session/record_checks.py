"""The checks on a record read back from disk (record.SessionRecord.from_json)."""

import logging
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claude_sessions.daemon.session.record import SessionRecord

logger = logging.getLogger(__name__)


def check_types(record: "SessionRecord") -> None:
    """Reject records whose fields were hand-edited into the wrong types."""
    text_fields = (record.id, record.repo_name, record.repo_path, record.claude_session_id)
    if not all(isinstance(value, str) and value for value in text_fields):
        raise ValueError(f"session record {record.id!r} has a blank or non-text id/repo field")
    numbers = (record.created_at, record.updated_at, record.cost_usd)
    if not all(isinstance(value, int | float) for value in numbers):
        raise ValueError(f"session record {record.id!r} has a non-numeric time or cost")
    if not isinstance(record.last_texts, list) or not all(
        isinstance(text, str) for text in record.last_texts
    ):
        raise ValueError(f"session record {record.id!r} has malformed last_texts")
    optional_texts = (
        record.parent,
        record.worktree,
        record.branch,
        record.current_task,
        record.last_handoff,
        record.next_step,
    )
    if not isinstance(record.name, str) or not all(
        value is None or isinstance(value, str) for value in optional_texts
    ):
        raise ValueError(f"session record {record.id!r} has a non-text agent field")
    if not isinstance(record.compaction_count, int) or not (
        record.ctx_pct is None or isinstance(record.ctx_pct, int | float)
    ):
        raise ValueError(f"session record {record.id!r} has a non-numeric context field")
    if not isinstance(record.scratch, bool):
        raise ValueError(f"session record {record.id!r} has a non-boolean scratch")
    if not (
        record.progress_pct is None
        or (isinstance(record.progress_pct, int) and not isinstance(record.progress_pct, bool))
    ):
        raise ValueError(f"session record {record.id!r} has a non-numeric progress_pct")
    counts = (record.message_seq, record.last_read_message_id)
    if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in counts):
        raise ValueError(f"session record {record.id!r} has a bad message count")
    if not (record.room_origin is None or isinstance(record.room_origin, str)) or not (
        record.room_policy is None or isinstance(record.room_policy, dict)
    ):
        raise ValueError(f"session record {record.id!r} has a malformed room tag or policy")
    stamps = (record.last_interaction_at, record.pinned_at, record.last_message_at)
    if not all(
        stamp is None or (isinstance(stamp, int | float) and not isinstance(stamp, bool))
        for stamp in stamps
    ):
        raise ValueError(f"session record {record.id!r} has a non-numeric interaction or pin time")


def drop_bad_cli_total(record: "SessionRecord") -> None:
    """Forget a cli_total_usd that isn't a finite number of 0 or more, keeping the record.

    It only says where a resume counts from, so it is never worth losing the agent over.
    """
    total = record.cli_total_usd
    if total is None:
        return
    # The range check also refuses NaN, infinity and an int too big for a float.
    is_number = isinstance(total, int | float) and not isinstance(total, bool)
    if not (is_number and 0 <= total <= sys.float_info.max):
        logger.warning("Session record %r has a bad cli_total_usd; ignoring it", record.id)
        record.cli_total_usd = None
