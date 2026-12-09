"""call_with_retry: run one trading-API call under the rate limit, retrying 429 and 5xx only.

Any other error (4xx: bad order, no funds, duplicate client_order_id) is final and goes
straight to the caller. Orders are safe to retry because each carries a fixed
client_order_id, so Alpaca refuses a second copy.
"""

from collections.abc import Callable
from dataclasses import dataclass

from trading_desk.broker.transport.errors import BrokerApiError
from trading_desk.broker.transport.rate_limit import TokenBucket


@dataclass(frozen=True)
class RetryPolicy:
    """How hard to retry a retryable error.

    Attributes:
        attempts: Total tries, the first included (>= 1).
        first_delay_s: Wait before the second try; doubles each time after.
        max_delay_s: Ceiling on one wait.
    """

    attempts: int = 5
    first_delay_s: float = 1.0
    max_delay_s: float = 30.0


DEFAULT_RETRY = RetryPolicy()


def call_with_retry[T](
    call: Callable[[], T],
    bucket: TokenBucket,
    sleep: Callable[[float], None],
    policy: RetryPolicy = DEFAULT_RETRY,
) -> T:
    """Run call, taking a rate-limit token per try, backing off exponentially on 429/5xx.

    Args:
        call: The API call (no arguments; bind them with a lambda).
        bucket: The book's rate limiter.
        sleep: Blocks for the given seconds (time.sleep; a no-op in tests).
        policy: Attempts and delays.

    Returns:
        What call returns.

    Raises:
        BrokerApiError: A non-retryable error, or the last retryable one once attempts run out.
    """
    delay = policy.first_delay_s
    for attempt in range(1, policy.attempts + 1):
        bucket.acquire()
        try:
            return call()
        except BrokerApiError as error:
            if not error.is_retryable or attempt == policy.attempts:
                raise
        sleep(delay)
        delay = min(delay * 2, policy.max_delay_s)
    raise AssertionError("unreachable: the loop returns or raises")
