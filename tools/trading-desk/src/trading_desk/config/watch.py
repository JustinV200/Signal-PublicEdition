"""The market watcher's tables: [stream] (symbol cap, watchlists, crypto news proxies) and
[signals] (thresholds).

Each is a frozen dataclass with code defaults; parse_* lays a TOML table over them. The
watcher (trading_desk.watcher, spec 7.4) reads them; nothing else does.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from trading_desk.config.checks import (
    ConfigError,
    integer,
    money,
    number,
    reject_unknown,
    symbol_list,
    table,
)

# Alpaca's free (Basic) IEX stream allows 30 stock symbols (spikes.md section 7). A paid
# plan would lift this; raise the bound only then, or the stream answers 405.
MAX_STREAM_SYMBOLS = 30
# Fewer bars than this can't give a return series (volatility needs two returns).
MIN_WINDOW_BARS = 3
# Liquid names streamed before any agent adds, so an empty book still sees the market.
# TODO: fill the watchlist from Alpaca's most-actives screener (GET
# /v1beta1/screener/stocks/most-actives) once the broker client has a data call for it.
DEFAULT_WATCHLIST_STOCKS = (
    "SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "AMZN", "TSLA", "META", "AMD",
)  # fmt: skip
DEFAULT_WATCHLIST_CRYPTO = ("BTC/USD", "ETH/USD")
# Alpaca's news (Benzinga) never tags crypto pairs, only company tickers (watcher README),
# so stories on these stand in for news on the pair: an exchange, the biggest corporate
# holder and the largest spot ETFs. Kept short: every proxy story is a flag on the pair.
DEFAULT_CRYPTO_NEWS_PROXIES = MappingProxyType(
    {"BTC/USD": ("COIN", "MSTR", "IBIT"), "ETH/USD": ("COIN", "ETHA")}
)
CRYPTO_SEPARATOR = "/"
# A regular session is 390 minutes; skipping more than that would mute stocks all day.
SESSION_MINUTES = 390


@dataclass(frozen=True)
class Stream:
    """Live stream size and the standing watchlists (spec 7.4).

    Attributes:
        max_symbols: Most stock symbols streamed at once (1-30). Held symbols are pinned;
            agent adds evict the lowest-ranked watchlist symbols.
        watchlist_stocks: Stocks streamed (and news-polled) with nothing held, best first.
            They fill the slots held symbols and agent adds leave, so the cap holds
            together with held; at most max_symbols of them.
        watchlist_crypto: Crypto pairs in "BASE/QUOTE" form (the crypto stream has no cap).
        crypto_news_proxies: Crypto pair -> stock tickers whose news also counts as news
            on the pair (read-only). A streamed pair's proxies are news-polled, not streamed.
    """

    max_symbols: int = MAX_STREAM_SYMBOLS
    watchlist_stocks: tuple[str, ...] = DEFAULT_WATCHLIST_STOCKS
    watchlist_crypto: tuple[str, ...] = DEFAULT_WATCHLIST_CRYPTO
    crypto_news_proxies: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: DEFAULT_CRYPTO_NEWS_PROXIES
    )


@dataclass(frozen=True)
class Signals:
    """Signal windows and flag thresholds (spec 7.4).

    Attributes:
        window_bars: Minute bars kept per symbol for volatility and the volume mean.
        momentum_bars: Bars the momentum / big-move change is measured over (< window_bars).
        big_move_pct: Price change over momentum_bars, in %, that raises a big-move flag.
        day_move_pct_stocks, day_move_pct_crypto: Change from the previous daily close, in
            %, that raises a day-move flag (a slow slide big_move misses). It raises again
            at each further whole multiple (2x, 3x) the same way, once per day each.
        volume_spike_multiple: Last bar volume over the window's mean volume that raises a
            volume-spike flag (>= 1).
        volume_min_move_pct: A volume spike flags only if the price also moved at least this
            much, in %, over momentum_bars (volume with no move is noise to triage).
        volume_min_baseline_usd_stocks, volume_min_baseline_usd_crypto: Dollars per bar the
            bars before a spike must average; under it any bar looks like a spike. Set per
            asset class because Alpaca's own crypto volume is far thinner than IEX stocks.
        volume_open_skip_minutes: Stock volume spikes in this many minutes after the 9:30 ET
            open don't flag (their baseline is the thin pre-market).
        near_level_pct: Distance to a position's stop or target, in % of that level, that
            raises a near-stop / near-target flag.
        cooldown_seconds: A repeat of the same flag (symbol + kind) within this is dropped.
    """

    window_bars: int = 30
    momentum_bars: int = 5
    big_move_pct: float = 3.0
    day_move_pct_stocks: float = 4.0
    day_move_pct_crypto: float = 5.0
    volume_spike_multiple: float = 3.0
    volume_min_move_pct: float = 0.5
    volume_min_baseline_usd_stocks: Decimal = Decimal(100_000)
    volume_min_baseline_usd_crypto: Decimal = Decimal(1_000)
    volume_open_skip_minutes: int = 15
    near_level_pct: float = 1.0
    cooldown_seconds: int = 900


def parse_stream(raw: dict[str, Any]) -> Stream:
    """[stream] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, Stream.__dataclass_fields__, "stream")
    max_symbols = integer(raw.get("max_symbols", MAX_STREAM_SYMBOLS), "stream.max_symbols", 1)
    if max_symbols > MAX_STREAM_SYMBOLS:
        raise ConfigError(
            f"config: stream.max_symbols must be <= {MAX_STREAM_SYMBOLS}, got {max_symbols}"
        )
    stocks = _watchlist(raw, "watchlist_stocks", DEFAULT_WATCHLIST_STOCKS, is_crypto=False)
    if len(stocks) > max_symbols:
        raise ConfigError(
            f"config: stream.watchlist_stocks has {len(stocks)} symbols; at most "
            f"stream.max_symbols ({max_symbols})"
        )
    crypto = _watchlist(raw, "watchlist_crypto", DEFAULT_WATCHLIST_CRYPTO, is_crypto=True)
    return Stream(max_symbols, stocks, crypto, _proxies(raw))


def _watchlist(
    raw: dict[str, Any], key: str, default: tuple[str, ...], *, is_crypto: bool
) -> tuple[str, ...]:
    """One [stream] watchlist: crypto pairs must read "BASE/QUOTE", stocks must not."""
    where = f"stream.{key}"
    return _checked_form(symbol_list(raw.get(key, list(default)), where), where, is_crypto)


def _proxies(raw: dict[str, Any]) -> Mapping[str, tuple[str, ...]]:
    """[stream.crypto_news_proxies], which replaces the defaults when given (read-only)."""
    if "crypto_news_proxies" not in raw:
        return DEFAULT_CRYPTO_NEWS_PROXIES
    where = "stream.crypto_news_proxies"
    proxies: dict[str, tuple[str, ...]] = {}
    for pair, tickers in table(raw, "crypto_news_proxies", "stream").items():
        (key,) = _checked_form(symbol_list([pair], where), where, is_crypto=True)
        proxies[key] = _checked_form(symbol_list(tickers, f"{where}.{key}"), where, False)
    return MappingProxyType(proxies)


def _checked_form(symbols: tuple[str, ...], where: str, is_crypto: bool) -> tuple[str, ...]:
    """symbols, if every one is a crypto pair ("BASE/QUOTE") or none is, as is_crypto says."""
    wrong = [s for s in symbols if (CRYPTO_SEPARATOR in s) != is_crypto]
    if wrong:
        form = 'crypto pairs like "BTC/USD"' if is_crypto else 'stock tickers (no "/")'
        raise ConfigError(f"config: {where} must hold {form}, got {', '.join(wrong)}")
    return symbols


def parse_signals(raw: dict[str, Any]) -> Signals:
    """[signals] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, Signals.__dataclass_fields__, "signals")
    base = Signals()
    signals = Signals(
        window_bars=integer(
            raw.get("window_bars", base.window_bars), "signals.window_bars", MIN_WINDOW_BARS
        ),
        momentum_bars=integer(
            raw.get("momentum_bars", base.momentum_bars), "signals.momentum_bars", 1
        ),
        big_move_pct=number(
            raw.get("big_move_pct", base.big_move_pct), "signals.big_move_pct", 0.1, 100.0
        ),
        **_day_moves(raw, base),
        volume_spike_multiple=number(
            raw.get("volume_spike_multiple", base.volume_spike_multiple),
            "signals.volume_spike_multiple",
            1.0,
        ),
        **_volume_gates(raw, base),
        near_level_pct=number(
            raw.get("near_level_pct", base.near_level_pct), "signals.near_level_pct", 0.0, 50.0
        ),
        cooldown_seconds=integer(
            raw.get("cooldown_seconds", base.cooldown_seconds), "signals.cooldown_seconds", 0
        ),
    )
    if signals.momentum_bars >= signals.window_bars:
        raise ConfigError("config: signals.momentum_bars must be less than signals.window_bars")
    return signals


def _day_moves(raw: dict[str, Any], base: Signals) -> dict[str, float]:
    """[signals]' day-move thresholds (stocks, crypto) as Signals fields, 0.1-100 each."""
    keys = ("day_move_pct_stocks", "day_move_pct_crypto")
    return {
        key: number(raw.get(key, getattr(base, key)), f"signals.{key}", 0.1, 100.0) for key in keys
    }


def _volume_gates(raw: dict[str, Any], base: Signals) -> dict[str, Any]:
    """[signals]' volume-spike gates (move, baseline, open skip) as Signals fields."""
    return {
        "volume_min_move_pct": number(
            raw.get("volume_min_move_pct", base.volume_min_move_pct),
            "signals.volume_min_move_pct",
            0.0,
            100.0,
        ),
        "volume_min_baseline_usd_stocks": money(
            raw.get("volume_min_baseline_usd_stocks", base.volume_min_baseline_usd_stocks),
            "signals.volume_min_baseline_usd_stocks",
        ),
        "volume_min_baseline_usd_crypto": money(
            raw.get("volume_min_baseline_usd_crypto", base.volume_min_baseline_usd_crypto),
            "signals.volume_min_baseline_usd_crypto",
        ),
        "volume_open_skip_minutes": _open_skip(raw, base),
    }


def _open_skip(raw: dict[str, Any], base: Signals) -> int:
    """signals.volume_open_skip_minutes, 0 to a full session."""
    where = "signals.volume_open_skip_minutes"
    minutes = integer(raw.get("volume_open_skip_minutes", base.volume_open_skip_minutes), where, 0)
    if minutes > SESSION_MINUTES:
        raise ConfigError(f"config: {where} must be <= {SESSION_MINUTES}, got {minutes}")
    return minutes
