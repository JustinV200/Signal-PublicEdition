"""Flags: what the watcher raises for Haiku triage (spec 7.4), and the buffer triage drains.

Triage (spec 7.5) wakes every few minutes and calls FlagBuffer.drain() for the batch. A
repeat of the same flag (same symbol and kind, and same news item for news hits) inside
the cooldown is dropped, so a symbol hovering at its stop doesn't flood triage. Day-move
flags skip the cooldown: DayMoves already raises each step only once.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from trading_desk.broker import symbol_key
from trading_desk.watcher.news import NewsItem

BIG_MOVE = "big_move"
DAY_MOVE = "day_move"
VOLUME_SPIKE = "volume_spike"
NEWS_HIT = "news_hit"
NEAR_STOP = "near_stop"
NEAR_TARGET = "near_target"
# Raised by the daemon from Finnhub earnings data (trading_desk.fundamentals), not by bars.
EARNINGS_SOON = "earnings_soon"
EARNINGS_REPORTED = "earnings_reported"

# Priority 0-100 (the KG's scale), higher first. A stop about to fill matters most.
BASE_PRIORITY = {
    NEAR_STOP: 80,
    # A fresh report moves prices like little else; one coming up on a held stock matters
    # (held only, so with the held bonus it sits at 60).
    EARNINGS_REPORTED: 65,
    BIG_MOVE: 60,
    DAY_MOVE: 55,
    NEAR_TARGET: 50,
    EARNINGS_SOON: 45,
    NEWS_HIT: 40,
    VOLUME_SPIKE: 30,
}
# Something happening to money already in play outranks the same thing on a watched symbol.
HELD_BONUS = 15
# Past this many remembered flag keys, the expired ones are forgotten.
PRUNE_KEYS_AT = 1000


@dataclass(frozen=True)
class Flag:
    """One thing triage should look at.

    Attributes:
        symbol: The symbol (Alpaca's form).
        kind: BIG_MOVE, DAY_MOVE, VOLUME_SPIKE, NEWS_HIT, NEAR_STOP, NEAR_TARGET,
            EARNINGS_SOON or EARNINGS_REPORTED.
        detail: Code-written description (numbers only, no outside text).
        at: When the triggering bar, trade or news item happened.
        priority: 0-100, higher first.
        news: For NEWS_HIT, the item. Its headline is untrusted outside text: frame it with
            agents.runtime.frame_untrusted before any model sees it.
        news_price: For NEWS_HIT, the price at or just before the story's publish time,
            from the watcher's minute bars; None when its bars don't reach back that far.
    """

    symbol: str
    kind: str
    detail: str
    at: datetime
    priority: int
    news: NewsItem | None = None
    news_price: Decimal | None = None


def priority_for(kind: str, is_held: bool) -> int:
    """The flag priority for kind, raised when the symbol is held."""
    return BASE_PRIORITY[kind] + (HELD_BONUS if is_held else 0)


class FlagBuffer:
    """Flags waiting for triage, with repeat suppression.

    Args:
        cooldown: A flag with the same key as one raised less than this long ago is dropped.
    """

    def __init__(self, cooldown: timedelta) -> None:
        self._cooldown = cooldown
        self._pending: list[Flag] = []
        # Flag key -> when it was last raised.
        self._last_raised: dict[tuple[str, str, str], datetime] = {}

    def push(self, flag: Flag) -> bool:
        """Queue flag unless it repeats one inside the cooldown. Returns True if queued."""
        if flag.kind == DAY_MOVE:
            # DayMoves raises each step once already; a cooldown would only drop new steps.
            self._pending.append(flag)
            return True
        key = (symbol_key(flag.symbol), flag.kind, flag.news.news_id if flag.news else "")
        last = self._last_raised.get(key)
        if last is not None and flag.at - last < self._cooldown:
            return False
        if len(self._last_raised) >= PRUNE_KEYS_AT:
            self._forget_cooled(flag.at)
        self._last_raised[key] = flag.at
        self._pending.append(flag)
        return True

    def _forget_cooled(self, now: datetime) -> None:
        """Drop keys whose cooldown has run out (news ids would otherwise pile up all day)."""
        self._last_raised = {
            key: at for key, at in self._last_raised.items() if now - at < self._cooldown
        }

    def drain(self) -> tuple[Flag, ...]:
        """Take every queued flag, highest priority first (oldest first within a priority)."""
        batch = sorted(self._pending, key=lambda flag: (-flag.priority, flag.at))
        self._pending = []
        return tuple(batch)

    def __len__(self) -> int:
        return len(self._pending)
