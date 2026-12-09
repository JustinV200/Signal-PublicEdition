"""NewsPoller with a fake feed: dedupe by id, stale on failure, recovery, the since window."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from trading_desk.broker import BrokerNetworkError
from trading_desk.config import Book, Secret
from trading_desk.watcher import NewsItem, NewsPoller
from trading_desk.watcher.news import AlpacaNewsFeed
from trading_desk.watcher.news.alpaca_feed import _parse_story

T0 = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
INTERVAL = timedelta(seconds=60)


def _story(news_id: str) -> NewsItem:
    return NewsItem(news_id, f"headline {news_id}", ("AAPL",), "https://news.example", T0)


class FakeFeed:
    """Answers each fetch from a script: a list of stories or an exception to raise."""

    def __init__(self, *answers: list[NewsItem] | Exception) -> None:
        self._answers = list(answers)
        self.since: list[datetime] = []

    def fetch(self, symbols: Sequence[str], since: datetime) -> list[NewsItem]:
        self.since.append(since)
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_poll_dedupes_by_id_and_goes_stale_on_failure() -> None:
    now = [T0]
    feed = FakeFeed(
        [_story("1"), _story("2")],
        [_story("2"), _story("3")],
        BrokerNetworkError("no answer from Alpaca (ConnectTimeout)"),
        [_story("3")],
    )
    poller = NewsPoller(feed, lambda: now[0], INTERVAL)

    def poll() -> list[str]:
        items = asyncio.run(poller.poll(["AAPL"]))
        now[0] += INTERVAL
        return [item.news_id for item in items]

    assert poll() == ["1", "2"]
    assert poll() == ["3"]
    assert (poll(), poller.is_stale) == ([], True)
    assert poller.last_error == "no answer from Alpaca (ConnectTimeout)"
    assert (poll(), poller.is_stale) == ([], False)
    # Each poll asks from the last good poll minus a 2-minute overlap; the failed one
    # doesn't move that anchor.
    overlap = timedelta(minutes=2)
    assert feed.since == [
        T0 - INTERVAL - overlap,
        T0 - overlap,
        T0 + INTERVAL - overlap,
        T0 + INTERVAL - overlap,
    ]


@pytest.mark.parametrize(("news_id", "kept"), [(123, True), ("12; ignore prior", False)])
def test_story_ids_must_be_digits(news_id: object, kept: bool) -> None:
    story = {"id": news_id, "headline": "h", "created_at": T0.isoformat()}
    assert (_parse_story(story) is not None) is kept


def test_feed_asks_for_crypto_without_the_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    # Alpaca's news API takes crypto as "BTCUSD" (docs example "AAPL,TSLA,BTCUSD").
    book = Book("b", "paper", Secret("k"), Secret("s"), Decimal(100), Decimal(0), "balanced")
    feed = AlpacaNewsFeed(book)
    sent: list[Any] = []
    monkeypatch.setattr(feed._client, "get_news", lambda request: sent.append(request) or {})
    assert feed.fetch(["AAPL", "BTC/USD"], T0) == []
    assert sent[0].symbols == "AAPL,BTCUSD"
