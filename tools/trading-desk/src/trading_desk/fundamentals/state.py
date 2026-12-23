"""EarningsState: the daemon's live earnings feature (client, cached data, flag memory).

Built once at start when [fundamentals] is on (build_earnings), else None and logged once,
so the desk runs without it. The daemon's fundamentals timer updates it.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime

from trading_desk.config import Fundamentals
from trading_desk.fundamentals.finnhub import FinnhubClient
from trading_desk.fundamentals.flags import EarningsFlagger
from trading_desk.fundamentals.models import EarningsData

logger = logging.getLogger(__name__)


@dataclass
class EarningsState:
    """The feature's state.

    Attributes:
        client: The Finnhub client.
        data: Everything cached (loaded from desk.db, reloaded after each fetch).
        flagger: Remembers today's earnings_soon flags.
        retry_at: After a rate limit or a round where every call failed, no fetch before
            this time.
        is_disabled: Finnhub refused the key; no more calls until a restart.
    """

    client: FinnhubClient
    data: EarningsData = field(default_factory=EarningsData)
    flagger: EarningsFlagger = field(default_factory=EarningsFlagger)
    retry_at: datetime | None = None
    is_disabled: bool = False


def build_earnings(config: Fundamentals) -> EarningsState | None:
    """The feature's state, or None (logged once) when it is off or has no key."""
    if not config.enabled:
        logger.info("fundamentals off ([fundamentals] enabled = false)")
        return None
    if not config.finnhub_key.is_set():
        logger.warning("fundamentals off: no [fundamentals] finnhub_key; deciding without earnings")
        return None
    return EarningsState(FinnhubClient(config.finnhub_key))
