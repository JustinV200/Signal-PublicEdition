"""Maintenance and exit timers: one book's failure never stops the other books."""

import asyncio

import pytest

from trading_desk.daemon.cycles import BookStatus, ExitTracker, check_exits, refresh_books

OTHER = "conservative"


class BrokenTracker:
    """An exit tracker that fails on any use."""

    def __getattr__(self, name: str) -> None:
        raise RuntimeError("tracker broke")


@pytest.mark.parametrize(("cycle", "prefix"), [(refresh_books, "refresh"), (check_exits, "exits")])
def test_failing_book_does_not_stop_the_next(make_desk, make_broker, cycle, prefix):
    desk = make_desk()
    broker = make_broker(OTHER)
    desk.brokers[OTHER], desk.book_ids[OTHER] = broker, broker.book_id()
    desk.state.books[OTHER], desk.exits[OTHER] = BookStatus(), ExitTracker(OTHER)
    desk.exits["aggressive"] = BrokenTracker()  # the first book fails
    ran: list[object] = []
    inline = desk.offload

    async def counting_offload(work):
        ran.append(work)
        return await inline(work)

    desk.offload = counting_offload
    asyncio.run(cycle(desk))
    assert len(ran) == 2  # the second book was still tried
    assert desk.state.books["aggressive"].last_error.startswith(prefix)
    assert desk.state.books[OTHER].last_error is None
