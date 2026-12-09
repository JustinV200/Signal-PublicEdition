"""trade_source: tag a trade with what started it, from the decision's trigger and flags.

Set by code only, never read from the model, so per-source results (`trading-desk stats`)
can show whether news-driven trades actually pay. Stored in trades.source (migration 0005).

Precedence when a symbol has several flags: news first (the bias being measured: if any
news flag names the symbol, the trade counts as news-driven), then the held-position
levels (near_stop, near_target), then big_move, day_move, then a research idea on the
symbol in today's brief (research), then volume_spike. A symbol with none of those takes a
scheduled trigger's name (premarket, eod, interrupt); anything else, e.g. an escalation
trade on a symbol nobody flagged, is "other".
"""

from trading_desk.agents.context import (
    TRIGGER_EOD,
    TRIGGER_INTERRUPT,
    TRIGGER_PREMARKET,
    ContextPack,
)
from trading_desk.broker import symbol_key
from trading_desk.watcher import (
    BIG_MOVE,
    DAY_MOVE,
    NEAR_STOP,
    NEAR_TARGET,
    NEWS_HIT,
    VOLUME_SPIKE,
)

SOURCE_NEWS = "news"
SOURCE_OTHER = "other"
SOURCE_RESEARCH = "research"
# (flag kind, source tag), highest precedence first.
FLAG_SOURCES = (
    (NEWS_HIT, SOURCE_NEWS),
    (NEAR_STOP, NEAR_STOP),
    (NEAR_TARGET, NEAR_TARGET),
    (BIG_MOVE, BIG_MOVE),
    (DAY_MOVE, DAY_MOVE),
    # Not a watcher flag: a research idea on the symbol counts as this kind (trade_source).
    (SOURCE_RESEARCH, SOURCE_RESEARCH),
    (VOLUME_SPIKE, VOLUME_SPIKE),
)
TRIGGER_SOURCES = (TRIGGER_PREMARKET, TRIGGER_EOD, TRIGGER_INTERRUPT)
# An OCC option symbol ends in YYMMDD + C/P + an 8-digit strike: 15 characters.
OCC_SUFFIX_LENGTH = 15


def trade_source(pack: ContextPack, symbol: str) -> str:
    """The source tag for a trade in `symbol` decided on `pack` (see the module doc).

    Args:
        pack: The decision's context pack (its trigger and flags).
        symbol: The trade's symbol; an option counts as its underlying.

    Returns:
        One of the FLAG_SOURCES tags, a TRIGGER_SOURCES trigger, or SOURCE_OTHER.
    """
    key = symbol_key(underlying(symbol))
    kinds = {flag.kind for flag in pack.flags if symbol_key(flag.symbol) == key}
    ideas = pack.research.ideas if pack.research else ()
    if any(symbol_key(idea.symbol) == key for idea in ideas):
        kinds.add(SOURCE_RESEARCH)
    for kind, source in FLAG_SOURCES:
        if kind in kinds:
            return source
    return pack.trigger if pack.trigger in TRIGGER_SOURCES else SOURCE_OTHER


def underlying(symbol: str) -> str:
    """An OCC option symbol's underlying ("TSLA250117C00300000" -> "TSLA"); others as is."""
    suffix = symbol[-OCC_SUFFIX_LENGTH:]
    is_option = (
        len(symbol) > OCC_SUFFIX_LENGTH
        and suffix[:6].isdigit()
        and suffix[6] in "CP"
        and suffix[7:].isdigit()
    )
    return symbol[:-OCC_SUFFIX_LENGTH] if is_option else symbol
