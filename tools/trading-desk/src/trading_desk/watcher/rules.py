"""Flag rules (spec 7.4): which flags a bar's signals, a price or a news story raise.

Pure functions; the Watcher feeds them and pushes the results into its FlagBuffer, which
does the cooldown. Details are code-written numbers, never outside text.
"""

from collections.abc import Collection, Mapping
from datetime import datetime, time, timedelta
from decimal import Decimal

from trading_desk.books import MARKET_TZ
from trading_desk.broker import Watch, symbol_key
from trading_desk.config import CRYPTO_SEPARATOR, Signals
from trading_desk.watcher.flags import (
    BIG_MOVE,
    NEAR_STOP,
    NEAR_TARGET,
    NEWS_HIT,
    VOLUME_SPIKE,
    Flag,
    priority_for,
)
from trading_desk.watcher.news import NewsItem
from trading_desk.watcher.signals import SymbolSignals

PERCENT = Decimal(100)
# The regular-session open. daemon.schedule has its own copy, but the daemon imports the
# watcher, so the watcher can't import it back.
STOCK_OPEN = time(9, 30)


def signal_flags(
    symbol: str, signals: SymbolSignals, config: Signals, is_held: bool, at: datetime
) -> list[Flag]:
    """Big-move and volume-spike flags for one symbol's fresh signals."""
    flags = []
    momentum = signals.momentum_pct
    if momentum is not None and abs(momentum) >= config.big_move_pct:
        detail = f"{momentum:+.2f}% over {config.momentum_bars} bars"
        flags.append(Flag(symbol, BIG_MOVE, detail, at, priority_for(BIG_MOVE, is_held)))
    if is_volume_spike(symbol, signals, config, at):
        detail = (
            f"volume {signals.volume_ratio:.1f}x the {config.window_bars}-bar mean "
            f"(${signals.baseline_usd:,.0f}/bar), price {momentum:+.2f}% over "
            f"{config.momentum_bars} bars"
        )
        flags.append(Flag(symbol, VOLUME_SPIKE, detail, at, priority_for(VOLUME_SPIKE, is_held)))
    return flags


def is_volume_spike(symbol: str, signals: SymbolSignals, config: Signals, at: datetime) -> bool:
    """Whether the bar starting at `at` is a volume spike worth triage.

    Volume alone was mostly noise on the 2026-12-08 paper day, so on top of the ratio the
    bars before must have traded enough dollars (per asset class), the price must have
    moved, and a stock bar must be past the open window (its baseline is pre-market).
    """
    ratio, momentum, baseline = signals.volume_ratio, signals.momentum_pct, signals.baseline_usd
    if ratio is None or momentum is None or baseline is None:
        return False
    is_crypto = CRYPTO_SEPARATOR in symbol
    floor = (
        config.volume_min_baseline_usd_crypto
        if is_crypto
        else config.volume_min_baseline_usd_stocks
    )
    return (
        ratio >= config.volume_spike_multiple
        and baseline >= floor
        and abs(momentum) >= config.volume_min_move_pct
        and (is_crypto or not _in_open_window(at, config.volume_open_skip_minutes))
    )


def _in_open_window(at: datetime, minutes: int) -> bool:
    """Whether `at` falls in the first `minutes` after the 9:30 ET stock open."""
    local = at.astimezone(MARKET_TZ)
    opened = datetime.combine(local.date(), STOCK_OPEN, MARKET_TZ)
    return opened <= local < opened + timedelta(minutes=minutes)


def level_flags(
    symbol: str, price: Decimal, watch: Watch, near_pct: float, at: datetime
) -> list[Flag]:
    """Near-stop / near-target flags for a code-watched position (spec 7.6: no broker-side
    bracket). A level already crossed counts as near. Adopted positions have no levels."""
    is_long = watch.qty > 0
    margin = Decimal(str(near_pct)) / PERCENT
    flags = []
    # A long's stop and a short's target sit below the price; the other two sit above.
    for kind, level, is_below in (
        (NEAR_STOP, watch.stop, is_long),
        (NEAR_TARGET, watch.target, not is_long),
    ):
        if level is None:
            continue
        is_near = price <= level * (1 + margin) if is_below else price >= level * (1 - margin)
        if is_near:
            name = "stop" if kind == NEAR_STOP else "target"
            detail = f"price {price} within {near_pct}% of {name} {level}"
            flags.append(Flag(symbol, kind, detail, at, priority_for(kind, is_held=True)))
    return flags


def news_flags(
    item: NewsItem,
    held: Collection[str],
    watched: Mapping[str, str],
    proxied: Mapping[str, Collection[str]],
) -> list[Flag]:
    """One news-hit flag per held or watched symbol the story is tagged with, plus one per
    crypto pair a tagged proxy stands in for (see _proxy_flags).

    Args:
        item: The story (its headline rides along untouched, as untrusted data).
        held: symbol_key set of held symbols.
        watched: symbol_key -> the watcher's own spelling of each streamed symbol. Flags use
            that spelling, never the story's, so the detail stays code-written.
        proxied: proxy ticker's symbol_key -> the streamed crypto pairs it stands in for.
    """
    flags = []
    for symbol in item.symbols:
        key = symbol_key(symbol)
        if key not in held and key not in watched:
            continue
        own = watched.get(key, key)
        detail = f"news {item.news_id} tags {own}"
        priority = priority_for(NEWS_HIT, key in held)
        flags.append(Flag(own, NEWS_HIT, detail, item.at, priority, news=item))
    return flags + _proxy_flags(item, held, proxied, {flag.symbol for flag in flags})


def _proxy_flags(
    item: NewsItem,
    held: Collection[str],
    proxied: Mapping[str, Collection[str]],
    flagged: Collection[str],
) -> list[Flag]:
    """News hits on crypto pairs from proxy tags: one per pair however many of its proxies
    the story carries, none for a pair already in flagged (tagged directly). The detail
    says "via" so the decider knows the story isn't about the pair itself. Proxy names
    come from config (a tag only matches a configured proxy), not from the story."""
    via: dict[str, dict[str, None]] = {}  # pair -> its proxies tagged, in tag order
    for symbol in item.symbols:
        proxy = symbol_key(symbol)
        for pair in proxied.get(proxy, ()):
            via.setdefault(pair, {})[proxy] = None
    return [
        Flag(
            pair,
            NEWS_HIT,
            f"news {item.news_id} via proxy {', '.join(proxies)}, not tagged {pair}",
            item.at,
            priority_for(NEWS_HIT, symbol_key(pair) in held),
            news=item,
        )
        for pair, proxies in via.items()
        if pair not in flagged
    ]
