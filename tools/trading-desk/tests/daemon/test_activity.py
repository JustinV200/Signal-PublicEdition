"""The through-the-day texts on a real decision cycle and triage batch (fake Alpaca)."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from trading_desk.agents.triage import TriageResult
from trading_desk.daemon.cycles import (
    CycleRequest,
    decision,
    run_cycle_safely,
    run_decision,
    send_digest,
    triage_batch,
)
from trading_desk.notify import ActivityFeed
from trading_desk.watcher import NEWS_HIT, Flag
from trading_desk.watcher.news import NewsItem

BOOK = "aggressive"
NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)


def _set_notifier(desk, **changes) -> None:
    """Change [notifier] on a built desk (and its feed)."""
    desk.settings = replace(desk.settings, notifier=replace(desk.settings.notifier, **changes))
    desk.feed = ActivityFeed(desk.settings.notifier)


DROP = "call1#1 (ABC) rejected twice: move\nalready priced in"


@pytest.mark.parametrize(
    ("is_decisions_on", "expected"),
    [
        # The decider's reason is folded into the one text that reports the order, and
        # the reviewer's drop rides along.
        (
            True,
            "[aggressive] Decision (premarket): BUY 10 XYZ at market placed. Why: test. | "
            "Not placed: call1#1 (ABC) rejected twice: move already priced in.",
        ),
        (False, "[aggressive] Trade placed: BUY 10 XYZ at market."),
    ],
)
def test_placed_trade_is_one_text_with_the_reason(make_desk, is_decisions_on, expected):
    desk = make_desk([["XYZ"]])
    _set_notifier(desk, decisions=is_decisions_on)
    scripted = desk.decide

    async def with_drop(pack, packet_id):
        return replace(await scripted(pack, packet_id), dropped=(DROP,))

    desk.decide = with_drop
    asyncio.run(run_decision(desk, BOOK, CycleRequest("premarket")))
    assert desk.notifier.texts == [expected]


def test_long_decision_is_split_and_every_order_is_texted(make_desk):
    symbols = [f"S{n:02}" for n in range(25)]
    desk = make_desk([symbols])
    asyncio.run(run_decision(desk, BOOK, CycleRequest("premarket")))
    texts = desk.notifier.texts
    assert len(texts) > 1 and all(len(text) <= 900 for text in texts)
    assert all(any(f"BUY 10 {symbol} " in text for text in texts) for symbol in symbols)


def test_decision_is_texted_even_when_the_follow_up_fails(make_desk, monkeypatch):
    async def broken(*args):
        raise RuntimeError("follow-up failed")

    monkeypatch.setattr(decision, "_after_placement", broken)
    desk = make_desk([["XYZ"]])
    asyncio.run(run_cycle_safely(desk, BOOK, CycleRequest("premarket")))
    assert desk.notifier.texts == [
        "[aggressive] Decision (premarket): BUY 10 XYZ at market placed. Why: test."
    ]
    assert "follow-up failed" in desk.state.books[BOOK].last_error


def _news_flag(symbol: str, news_id: str) -> Flag:
    headline = "Acme beats\nestimates https://news.example/a?token=TOK9"
    item = NewsItem(news_id, headline, ("ACME", "ACMF"), "", NOW)
    return Flag(symbol, NEWS_HIT, "news", NOW, 40, news=item)


def test_escalated_story_is_texted_once_and_a_pass_waits_for_the_digest(make_desk):
    desk = make_desk([[], []])

    async def escalate(flags, held):
        return TriageResult(escalate=True, reasons=("earnings beat\nworth a look",))

    desk.triage = escalate
    scripted, reasons = desk.decide, ["", "move already\npriced in"]

    async def with_reason(pack, packet_id):
        # The second pass carries the decider's own why; the first falls back to triage's.
        return replace(await scripted(pack, packet_id), reason=reasons.pop(0))

    desk.decide = with_reason
    batch = (_news_flag("ACME", "n1"), _news_flag("ACMF", "n1"))

    async def run() -> None:
        await triage_batch(desk, batch)
        await triage_batch(desk, batch)  # the same story again later: no second text
        await send_digest(desk)  # not due yet
        desk.clock = lambda: datetime.now(UTC) + timedelta(hours=3)
        await send_digest(desk)

    asyncio.run(run())
    news, digest = desk.notifier.texts
    assert news == (
        "News ACME, ACMF: Acme beats estimates. Triage: earnings beat worth a look. "
        "Sent to: aggressive."
    )
    assert digest.startswith("Since ")
    assert ". 2 passes: " in digest
    assert "ACME, ACMF (aggressive): no trade (triage: earnings beat worth" in digest
    assert "ACME, ACMF (aggressive): move already priced in" in digest
