"""review_trades: one fresh-context day-reviewer call that gates every order (spec 7.16).

The reviewer gets only the proposed orders with their theses (trade_view), the rendered
context pack and book state: never the decider's conversation or raw answer. The orders'
text is model-written, so it goes in framed as untrusted. It fails closed: a trade with
no valid verdict is rejected.
"""

import logging
from dataclasses import dataclass
from typing import Any

from trading_desk.agents.decider import (
    CallConfig,
    ProposedTrade,
    RoleSpec,
    trade_view,
    with_stance,
)
from trading_desk.agents.runtime import frame_untrusted

logger = logging.getLogger(__name__)

ROLE = "day_reviewer"
NO_VERDICT = "reviewer gave no valid verdict for this trade"

SYSTEM_PROMPT = (
    "You are the trading desk's day reviewer. You did not propose these orders and have "
    "no access to the decider's reasoning beyond each thesis. Check each order against the "
    "book's state, positions and flags: is the thesis sound, are stop and target sensible "
    "for the entry, is the size reasonable for the book, does it repeat or contradict an "
    "open trade, or an order already approved this round (listed when there are any)? "
    "Code enforces the money limits, so judge the trade itself. For each opening order, "
    "weigh the bear case before you decide. Reject a news-driven entry by default when the "
    "flag's move since the headline already covers most of the distance from entry to "
    "target, when that move is unknown, or when its priced_in is weak, vague or ignores "
    "those numbers. Give exactly one "
    'verdict per order: {"proposal_id": str, "approve": bool, "reason": str} '
    "(one sentence; on a rejection, what would fix it)."
)
SPEC = RoleSpec(ROLE, SYSTEM_PROMPT, {"verdicts": list})
# Fronts the book's stance (decider.stance_for) so the reviewer holds each book to its own
# bar: an active aggressive book shouldn't be rejected for not being conservative.
STANCE_LINE = "Judge each order by this book's stance, which its decider was also given: "
MODEL_TEXT_NOTE = "their thesis text was written by the decider model"


@dataclass(frozen=True)
class Verdict:
    """The reviewer's call on one trade."""

    approve: bool
    reason: str


async def review_trades(
    pack_text: str,
    trades: tuple[ProposedTrade, ...],
    packet_id: str,
    config: CallConfig,
    *,
    stance: str = "",
) -> dict[str, Verdict]:
    """Ask a fresh reviewer for a verdict on each trade.

    Args:
        pack_text: render_pack's output (book state included).
        trades: The trades to gate.
        packet_id: The decision packet's id.
        config: The reviewer's model, timeout and log.
        stance: The book's stance paragraph (stance_for); "" adds none.

    Returns:
        proposal_id -> Verdict for every trade given; missing or malformed verdicts are
        rejections.

    Raises:
        UsageExhausted, AgentError: From run_agent; nothing is approved.
    """
    views = [trade_view(trade) for trade in trades]
    orders = frame_untrusted("proposed_orders", views, f"Orders to review; {MODEL_TEXT_NOTE}.")
    prompt = f"{pack_text}\n\n{orders}\n\nGive your verdicts."
    spec = with_stance(SPEC, f"{STANCE_LINE}{stance}" if stance else "")
    result = await config.call(spec, prompt, packet_id)
    given = _valid_verdicts(result.output["verdicts"])
    ids = [trade.proposal.proposal_id for trade in trades]
    return {pid: given.get(pid, Verdict(False, NO_VERDICT)) for pid in ids}


def with_approved(pack_text: str, approved: list[ProposedTrade]) -> str:
    """The pack plus the orders already approved this round, framed, so the revise round
    (decider and reviewer) can spot a revision that duplicates one. Unchanged if none."""
    if not approved:
        return pack_text
    views = [trade_view(trade) for trade in approved]
    note = f"Orders already approved this round; {MODEL_TEXT_NOTE}."
    return f"{pack_text}\n\n{frame_untrusted('approved_orders', views, note)}"


def _valid_verdicts(items: list[Any]) -> dict[str, Verdict]:
    """The well-formed verdicts by proposal_id; a malformed one is logged and skipped."""
    verdicts: dict[str, Verdict] = {}
    for item in items:
        if not isinstance(item, dict):
            logger.warning("reviewer verdict skipped, not an object: %r", item)
            continue
        pid, approve, reason = item.get("proposal_id"), item.get("approve"), item.get("reason")
        if isinstance(pid, str) and isinstance(approve, bool) and isinstance(reason, str):
            # Two verdicts for one order: a rejection wins (fail closed).
            earlier = verdicts.get(pid)
            verdicts[pid] = earlier if earlier and not earlier.approve else Verdict(approve, reason)
        else:
            logger.warning("reviewer verdict skipped, malformed: %r", item)
    return verdicts
