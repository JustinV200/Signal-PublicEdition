"""decide_and_review: decider -> reviewer -> one revise round -> reviewer (spec 7.6, 7.16).

The reviewer gates every order. Rejected orders go back to the decider once, with the
reasons; the revised ones are reviewed by a new fresh reviewer call, and a second
rejection drops the trade. The revise round (decider and reviewer) also sees the orders
the first review approved, so a revision that duplicates one can be caught. Usage running
out at any step raises UsageExhausted, so nothing from the batch is placed (spec 7.11: no
new trades). Each approved trade leaves tagged with its code-set source (source.py).
Each approved trade also carries the reviewer's verdict reason (review_note).
Every call gets the book's stance (decider.stance_for on the pack's preset).

On-demand research: with a `lookup` wired, the decider may ask for research before it
decides, round after round (research_rounds.py). The findings stay in the pack text the
reviewer and the revise round see, so they judge the trades on the same evidence.
"""

import logging
from dataclasses import dataclass, replace

from trading_desk.agents.context import ContextPack
from trading_desk.agents.decider import (
    CallConfig,
    DeciderConfig,
    ProposedTrade,
    revise,
    stance_for,
)
from trading_desk.agents.review.research_rounds import ResearchLookup, first_decision
from trading_desk.agents.review.review import Verdict, review_trades, with_approved
from trading_desk.agents.review.source import trade_source
from trading_desk.agents.runtime import AgentError, UsageExhausted

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReviewSetup:
    """What a reviewed decision needs.

    Attributes:
        decider: The decider's settings (Settings.models.decider, leveraged ETFs).
        reviewer: The reviewer's call settings (Settings.models.reviewer).
        lookup: Runs the decider's research requests; None when on-demand research is off
            (the decider is then never offered it).
    """

    decider: DeciderConfig
    reviewer: CallConfig
    lookup: ResearchLookup | None = None

    def for_book(self, preset: str) -> "ReviewSetup":
        """This setup with the decider's stance set for a book's preset, and the research
        offer on exactly when a lookup is wired."""
        decider = replace(
            self.decider, stance=stance_for(preset), can_research=self.lookup is not None
        )
        return replace(self, decider=decider)


@dataclass(frozen=True)
class ReviewedBatch:
    """A reviewed decision.

    Attributes:
        approved: Trades to place, first-round and revised ones, each with its source.
        dropped: One line per trade that won't be placed (malformed, rejected twice,
            withdrawn, or its revise round failed), for the caller to journal.
        daily_summary: The decider's EOD summary ("" otherwise).
        reason: The decider's one-line why for its final answer, given whether it traded
            or passed (model-written, untrusted; "" when it gave none). Also in that
            decider call's decision-log record (output.reason).
    """

    approved: tuple[ProposedTrade, ...]
    dropped: tuple[str, ...]
    daily_summary: str
    reason: str = ""


async def decide_and_review(pack: ContextPack, packet_id: str, setup: ReviewSetup) -> ReviewedBatch:
    """Run one reviewed decision for a book.

    Args:
        pack: The book's context.
        packet_id: The decision packet's id, on every call's log record.
        setup: Both roles' call settings.

    Returns:
        The approved trades and what was dropped.

    Raises:
        UsageExhausted: At any call; the caller runs usage-out and places nothing.
        AgentError: A decider call (any research round's) or the first review's call
            failed; nothing is approved.
    """
    setup = setup.for_book(pack.preset)
    first, pack_text, ignored = await first_decision(pack, packet_id, setup.decider, setup.lookup)
    dropped = ignored + list(first.dropped)
    if not first.trades:
        return ReviewedBatch((), tuple(dropped), first.daily_summary, first.reason)
    verdicts = await _review(pack_text, first.trades, packet_id, setup)
    approved = [
        _noted(t, verdicts) for t in first.trades if verdicts[t.proposal.proposal_id].approve
    ]
    rejected = [
        (t, verdicts[t.proposal.proposal_id].reason)
        for t in first.trades
        if not verdicts[t.proposal.proposal_id].approve
    ]
    if rejected:
        round_two = with_approved(pack_text, approved)
        revised, revise_dropped = await _revise_round(round_two, rejected, packet_id, setup)
        approved += revised
        dropped += revise_dropped
    for line in dropped:
        logger.warning("packet %s: %s", packet_id, line)
    tagged = tuple(replace(t, source=trade_source(pack, t.proposal.symbol)) for t in approved)
    return ReviewedBatch(tagged, tuple(dropped), first.daily_summary, first.reason)


async def _revise_round(
    pack_text: str, rejected: list[tuple[ProposedTrade, str]], packet_id: str, setup: ReviewSetup
) -> tuple[list[ProposedTrade], list[str]]:
    """The one revise round on `pack_text` (the pack plus the approved orders): (approved
    revisions, drop lines). Only usage-out escapes, so a failed revise call can't cost
    the trades the first review already approved."""
    try:
        second = await revise(pack_text, rejected, packet_id, setup.decider)
        verdicts = {}
        if second.trades:
            verdicts = await _review(pack_text, second.trades, packet_id, setup)
    except UsageExhausted:
        raise
    except AgentError as error:
        return [], [_first_rejections(rejected, f"revise round failed ({error})")]
    approved = [
        _noted(t, verdicts) for t in second.trades if verdicts[t.proposal.proposal_id].approve
    ]
    dropped = [*second.dropped] + [
        f"{t.proposal.proposal_id} ({t.proposal.symbol}) rejected twice: "
        f"{verdicts[t.proposal.proposal_id].reason}"
        for t in second.trades
        if not verdicts[t.proposal.proposal_id].approve
    ]
    withdrawn = max(0, len(rejected) - len(second.trades) - len(second.dropped))
    if withdrawn:
        why = f"decider withdrew {withdrawn} of {len(rejected)} rejected trades"
        dropped.append(_first_rejections(rejected, why))
    return approved, dropped


async def _review(
    pack_text: str, trades: tuple[ProposedTrade, ...], packet_id: str, setup: ReviewSetup
) -> dict[str, Verdict]:
    """One reviewer call, held to the same stance the decider was given."""
    stance = setup.decider.stance
    return await review_trades(pack_text, trades, packet_id, setup.reviewer, stance=stance)


def _noted(trade: ProposedTrade, verdicts: dict[str, Verdict]) -> ProposedTrade:
    """trade with the reviewer's reason for approving it (stored with its thesis)."""
    return replace(trade, review_note=verdicts[trade.proposal.proposal_id].reason)


def _first_rejections(rejected: list[tuple[ProposedTrade, str]], why: str) -> str:
    """One drop line: why, then each first-round rejection. Revisions are new trades with
    new ids, so a withdrawn one can't be told apart from a revised one; list them all."""
    reasons = "; ".join(f"{t.proposal.proposal_id} ({t.proposal.symbol}): {r}" for t, r in rejected)
    return f"{why}; first rejections: {reasons}"
