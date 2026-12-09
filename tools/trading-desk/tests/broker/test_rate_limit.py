"""TokenBucket blocks once the per-minute budget is spent."""

from trading_desk.broker.transport.rate_limit import TokenBucket


def test_sleeps_once_tokens_are_used_up():
    now = [0.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    bucket = TokenBucket(60, clock=lambda: now[0], sleep=sleep)  # 1 token per second
    for _ in range(60):
        bucket.acquire()
    assert sleeps == []
    bucket.acquire()
    assert sleeps == [1.0]
