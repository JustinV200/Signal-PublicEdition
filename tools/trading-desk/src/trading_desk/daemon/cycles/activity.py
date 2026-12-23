"""The through-the-day texts (spec 7.12): escalated news, each decision and the pass digest.

Hooks the cycles call: text_news when triage escalates (one text per story, however many
books it goes to), text_decision at the end of every decision cycle that got an answer,
send_digest on the maintenance tick. Desk.feed (notify.ActivityFeed) applies the hourly
cap and holds passes and capped texts for the digest. Texts go through Desk.text (secrets
masked, sent on a thread). The three hooks never raise (best_effort): an error is logged,
so a text can't skip the decision cycles, the limit-trip texts, the halt or the backup.
"""

import functools
import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

from trading_desk.agents.decider import ProposedTrade
from trading_desk.agents.execution import PlacementReport
from trading_desk.agents.review import ReviewedBatch
from trading_desk.broker import LegOutcome, Proposal
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.pack import CycleRequest
from trading_desk.notify import (
    OrderNote,
    Trade,
    clean_text,
    decision_texts,
    news_text,
    order_phrase,
    pass_line,
    reason_line,
)
from trading_desk.watcher import NEWS_HIT, Flag, NewsItem

logger = logging.getLogger(__name__)

PLACED = "placed"
# A pass on an escalation names at most this many flagged symbols.
MAX_PASS_SYMBOLS = 3
ERROR_CHARS = 80


def best_effort[**P](
    hook: Callable[P, Awaitable[None]],
) -> Callable[P, Awaitable[None]]:
    """hook, with any error logged instead of raised (texts are best effort)."""

    @functools.wraps(hook)
    async def run(*args: P.args, **kwargs: P.kwargs) -> None:
        try:
            await hook(*args, **kwargs)
        except Exception:  # noqa: BLE001 - a text must never stop the work around it
            logger.exception("%s failed", hook.__name__)

    return run


@best_effort
async def text_news(desk: Desk, flags: tuple[Flag, ...], reasons: tuple[str, ...]) -> None:
    """Text each escalated news story once: its symbols, headline, triage's reasons and the
    books whose cycles it goes to. A story flagged on several symbols is one text."""
    if not desk.feed.config.news:
        return
    books = [book for book in desk.brokers if desk.state.can_trade(book)]
    stories: dict[str, tuple[NewsItem, set[str]]] = {}
    for flag in flags:
        if flag.kind == NEWS_HIT and flag.news is not None:
            stories.setdefault(flag.news.news_id, (flag.news, set()))[1].add(flag.symbol)
    now = desk.clock()
    for news_id, (item, symbols) in stories.items():
        if not desk.feed.is_new_story(news_id):
            continue
        text = news_text(sorted(symbols), item.headline, reasons, books)
        if desk.feed.admit(text, now):
            await desk.text(text)


@best_effort
async def text_decision(
    desk: Desk,
    book: str,
    request: CycleRequest,
    batch: ReviewedBatch,
    report: PlacementReport | None,
) -> None:
    """Text one book's decision: each trade with its outcome and the decider's reason, and
    the trades not placed. A decision with no trades goes in the pass digest instead.

    Args:
        desk: The running desk.
        book: The book's name.
        request: Why the cycle ran (trigger; flags, and triage notes for a pass's why
            when the decider gave none).
        batch: The reviewed decision.
        report: What placing the approved trades did; None when nothing was placed.
    """
    if not desk.feed.config.decisions:
        return
    now = desk.clock()
    notes = [] if report is None else [_order_note(book, t, o) for t, o in report.results]
    if not notes and not batch.dropped:
        desk.feed.add_pass(pass_line(book, _pass_subject(request), _pass_why(request, batch)), now)
        return
    # A placed order always goes now: these texts stand in for its trade texts. A long
    # decision is split over several texts, each counted toward the cap.
    is_placed = any(note.outcome == PLACED for note in notes)
    for text in decision_texts(book, request.trigger, notes, batch.dropped):
        if desk.feed.admit(text, now, is_must_send=is_placed):
            await desk.text(text)


@best_effort
async def send_digest(desk: Desk) -> None:
    """Text the pass digest when one is due (notify.ActivityFeed.take_digest)."""
    text = desk.feed.take_digest(desk.clock())
    if text is not None:
        await desk.text(text)


def sent_trade(book: str, proposal: Proposal, order: dict[str, Any]) -> Trade:
    """The text's view of a sent order: Alpaca's side and size, the limit price if any."""
    size = f"${order['notional']}" if order.get("notional") else str(order.get("qty", ""))
    price = order.get("filled_avg_price") or order.get("limit_price")
    return Trade(
        book=book,
        status=PLACED,
        side=str(order.get("side", proposal.side)),
        symbol=proposal.symbol,
        size=size,
        price=None if price is None else Decimal(str(price)),
    )


def _order_note(book: str, trade: ProposedTrade, outcomes: tuple[LegOutcome, ...]) -> OrderNote:
    """One trade's note: its sent legs, or the proposal and why nothing went."""
    proposal, thesis = trade.proposal, trade.thesis
    reason = reason_line(thesis.catalyst, thesis.why, thesis.rationale)
    sent = [o.order for o in outcomes if o.order is not None]
    if sent:
        order = " + ".join(order_phrase(sent_trade(book, proposal, o)) for o in sent)
        return OrderNote(order, PLACED, reason)
    return OrderNote(order_phrase(_proposed_trade(book, proposal)), _why_not_sent(outcomes), reason)


def _proposed_trade(book: str, proposal: Proposal) -> Trade:
    """A proposal that wasn't sent, in the trade text's shape (its own size and limit)."""
    size = f"${proposal.notional}" if proposal.notional else str(proposal.qty)
    return Trade(book, "", proposal.side, proposal.symbol, size, proposal.limit_price)


def _why_not_sent(outcomes: tuple[LegOutcome, ...]) -> str:
    """ "blocked by <guard rules>", "not sent: <error>", or the account couldn't be read."""
    rules = [
        reason.rule
        for o in outcomes
        if o.decision is not None and not o.decision.is_sendable
        for reason in o.decision.reasons
    ]
    if rules:
        return "blocked by " + ", ".join(dict.fromkeys(rules))
    errors = [o.error for o in outcomes if o.error]
    if errors:
        return "not sent: " + clean_text(errors[0], ERROR_CHARS)
    return "not sent (account unreadable)"


def _pass_subject(request: CycleRequest) -> str:
    """What a pass was about: the flagged symbols, or the scheduled run's trigger."""
    symbols = sorted({flag.symbol for flag in request.flags})
    if not symbols:
        return f"{request.trigger} run"
    extra = len(symbols) - MAX_PASS_SYMBOLS
    return ", ".join(symbols[:MAX_PASS_SYMBOLS]) + (f" +{extra}" if extra > 0 else "")


def _pass_why(request: CycleRequest, batch: ReviewedBatch) -> str:
    """The decider's one-line why (batch.reason, model text: pass_line cleans it), else
    "no trade" with triage's notes on an escalation."""
    if batch.reason.strip():
        return batch.reason
    notes = "; ".join(request.notes)
    return f"no trade (triage: {notes})" if notes else "no trade"
