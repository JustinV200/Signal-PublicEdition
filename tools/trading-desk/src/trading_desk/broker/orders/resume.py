"""resume: finish a proposal that was already placed, by client_order_id, never re-split.

Legs are split from the positions at the time; once a close fills, the position is gone,
so splitting again would send the retry as a brand-new opening order. Instead each recorded
leg is looked up at Alpaca by its id. One Alpaca never saw (404) is marked failed; the next
try re-sends it only when no other leg of the proposal is recorded. With two legs, the
other one resumes and the unrecorded/failed one is never sent (e.g. the open after a
close), which is intended. Legs never recorded are not sent.
"""

from trading_desk.broker.orders.legs import CLOSE, OPEN
from trading_desk.broker.orders.outcome import LegOutcome
from trading_desk.broker.orders.proposal import Proposal
from trading_desk.broker.orders.status import client_order_id, read_back
from trading_desk.broker.session import BookBroker
from trading_desk.broker.transport.errors import BrokerError


def resume(broker: BookBroker, proposal: Proposal, recorded: list) -> tuple[LegOutcome, ...]:
    """Look up each recorded leg at Alpaca and report it; nothing new is sent.

    Args:
        broker: The book's handle.
        proposal: The retried proposal.
        recorded: Its orders_log rows that didn't fail (records.recorded_legs), in leg order.

    Returns:
        One outcome per leg looked up; stops at the first that can't be confirmed.
    """
    open_cid = client_order_id(broker.book.name, proposal.proposal_id, OPEN)
    outcomes: list[LegOutcome] = []
    for row in recorded:
        cid = row["client_order_id"]
        role = OPEN if cid == open_cid else CLOSE
        try:
            # Stores the answer; a 404 marks the leg failed so the next try resends it.
            order = read_back(broker, cid)
        except BrokerError as error:
            outcomes.append(LegOutcome(role, error=f"leg not confirmed at Alpaca: {error}"))
            break
        # A recorded opening leg without a bracket is watched in code, as when first sent.
        is_watched = role == OPEN and order.get("order_class") != "bracket"
        outcomes.append(LegOutcome(role, order=order, needs_code_watch=is_watched))
    return tuple(outcomes)
