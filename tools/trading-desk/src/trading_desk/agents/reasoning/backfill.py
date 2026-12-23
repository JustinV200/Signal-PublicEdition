"""backfill_reasoning: the one-time pass that summarises old theses (D81).

Dry run (config None) only lists them. A real run makes one Haiku call per thesis, saving
each as it lands, so a stop partway keeps what's done and a rerun picks up the rest.
"""

import logging
import sqlite3
from dataclasses import dataclass

from trading_desk.agents.decider import CallConfig
from trading_desk.agents.reasoning.rows import PendingThesis, pending_theses, save_summary
from trading_desk.agents.reasoning.summarise import summarise_thesis
from trading_desk.agents.runtime import AgentError, UsageExhausted

logger = logging.getLogger(__name__)
NO_SUMMARY = "no usable summary"


@dataclass(frozen=True)
class BackfillReport:
    """pending: trades found; summarised: rows written; failed: (trade_id, why) pairs;
    stopped: usage ran out, so the rest wait for the next run."""

    pending: tuple[PendingThesis, ...]
    summarised: int = 0
    failed: tuple[tuple[int, str], ...] = ()
    stopped: bool = False


async def backfill_reasoning(db: sqlite3.Connection, config: CallConfig | None) -> BackfillReport:
    """Summarise every pending thesis, one call at a time, each saved (committed) as it
    lands. config None = dry run: list the pending theses, no model call, no write.
    A BadAgentOutput/AgentTimeout/AgentFailed on one thesis is recorded in `failed` and the
    run goes on; None from summarise_thesis is failed "no usable summary"; UsageExhausted
    stops the run (stopped=True); OSError propagates."""
    pending = tuple(pending_theses(db))
    if config is None:
        return BackfillReport(pending)
    done = 0
    failed: list[tuple[int, str]] = []
    for thesis in pending:
        try:
            fields = await summarise_thesis(thesis, config)
        except UsageExhausted:
            return BackfillReport(pending, done, tuple(failed), stopped=True)
        except AgentError as error:
            logger.warning("backfill #%s failed: %s", thesis.trade_id, error)
            failed.append((thesis.trade_id, f"{type(error).__name__}: {error}"))
            continue
        if fields is None:
            failed.append((thesis.trade_id, NO_SUMMARY))
        elif save_summary(db, thesis.trade_id, fields):
            done += 1
    return BackfillReport(pending, done, tuple(failed))
