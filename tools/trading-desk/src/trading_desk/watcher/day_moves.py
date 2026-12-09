"""Day-move flags: a symbol up or down a set % from its previous daily close.

big_move only sees a fast move inside a few minutes, so a slide over a whole day never
flags. The daemon fetches day stats (Alpaca snapshots) on the triage timer and hands them
to the Watcher, which asks DayMoves whether each symbol has crossed a new step.

The reference is the previous daily bar's close for both asset classes: for stocks that is
yesterday's close; for 24/7 crypto it is the price when today's daily bar opened. Each
direction flags once per step (1x, 2x, ... the threshold) per reference, so a new daily
bar (a new reference) starts the count over.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from trading_desk.broker import symbol_key
from trading_desk.config import CRYPTO_SEPARATOR, Signals
from trading_desk.watcher.day_stats import DayStats
from trading_desk.watcher.flags import DAY_MOVE, Flag, priority_for

PERCENT = Decimal(100)


@dataclass
class _Fired:
    """The steps already flagged for one symbol against one reference price."""

    reference: Decimal
    # Direction (+1 up, -1 down) -> the highest step flagged that way.
    steps: dict[int, int] = field(default_factory=dict)


class DayMoves:
    """Raises a symbol's day-move flag once per new step, per direction, per day.

    Args:
        config: [signals] (day_move_pct_stocks / day_move_pct_crypto).
    """

    def __init__(self, config: Signals) -> None:
        self._config = config
        # symbol_key -> what has fired against its current reference.
        self._fired: dict[str, _Fired] = {}

    def check(self, symbol: str, day: DayStats, is_held: bool, at: datetime) -> Flag | None:
        """The day-move flag for symbol's stats, or None (no data, under the threshold or
        this step already flagged)."""
        reference, last = day.prev_close, day.last
        if reference is None or last is None or reference <= 0:
            return None
        move = float((last - reference) / reference * PERCENT)
        threshold = (
            self._config.day_move_pct_crypto
            if CRYPTO_SEPARATOR in symbol
            else self._config.day_move_pct_stocks
        )
        step = int(abs(move) // threshold)
        if step == 0:
            return None
        key = symbol_key(symbol)
        fired = self._fired.get(key)
        if fired is None or fired.reference != reference:
            fired = self._fired[key] = _Fired(reference)
        direction = 1 if move > 0 else -1
        if step <= fired.steps.get(direction, 0):
            return None
        fired.steps[direction] = step
        detail = f"{move:+.2f}% vs previous close {reference} (last {last})"
        return Flag(symbol, DAY_MOVE, detail, at, priority_for(DAY_MOVE, is_held))
