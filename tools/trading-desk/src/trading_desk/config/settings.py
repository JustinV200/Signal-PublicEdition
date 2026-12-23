"""load_settings: config.toml over the code defaults, validated into a frozen Settings.

Top-level fred_api_key plus the tables [pack], [big_win], [trading], [models], [pdt],
[cadence], [notifier], [research], [fundamentals], [sources], [stream], [signals],
[presets.<name>], [limits.<name>] and [[books]]. A missing file means all defaults and no
books. config.example.toml documents every key.
"""

import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from trading_desk.config.books import Book, parse_book
from trading_desk.config.checks import (
    ConfigError,
    integer,
    number,
    reject_unknown,
    string,
    symbols,
    table,
    wrong_type,
)
from trading_desk.config.knobs import (
    DEFAULT_LIMITS,
    DEFAULT_PRESETS,
    PRESET_NAMES,
    Preset,
    RiskLimits,
    parse_limits,
    parse_preset,
)
from trading_desk.config.models import Models, parse_models
from trading_desk.config.paths import DEFAULT_CONFIG_PATH
from trading_desk.config.secret import Secret
from trading_desk.config.sections import (
    Cadences,
    Fundamentals,
    Notifier,
    PdtRule,
    Research,
    parse_cadences,
    parse_fundamentals,
    parse_notifier,
    parse_pdt,
    parse_research,
    parse_sources,
)
from trading_desk.config.watch import Signals, Stream, parse_signals, parse_stream

TOP_LEVEL_KEYS = (
    "fred_api_key",
    "pack",
    "big_win",
    "models",
    "pdt",
    "cadence",
    "notifier",
    "research",
    "fundamentals",
    "sources",
    "presets",
    "limits",
    "books",
    "trading",
    "stream",
    "signals",
)
DEFAULT_CONTEXT_PACK_TOKENS = 2000
# Below this a context pack can't hold even the pinned items.
MIN_CONTEXT_PACK_TOKENS = 200
DEFAULT_BIG_WIN_THRESHOLD_PCT = 50.0
# Alpaca's trading API allows 200 requests/min per account (spikes.md section 7); more
# would only earn 429s.
MAX_TRADING_RPM = 200
# [trading] leveraged_etfs default: common 2x/3x and inverse US ETFs. The decider marks a
# trade leveraged when the model says so OR its symbol is here, so a known one can't
# dodge a preset that bans leveraged ETFs; the model may still flag ones not listed.
# fmt: off
DEFAULT_LEVERAGED_ETFS = frozenset({
    "TQQQ", "SQQQ", "QLD", "QID", "UPRO", "SPXU", "SPXL", "SPXS", "SSO", "SDS",
    "UDOW", "SDOW", "TNA", "TZA", "SOXL", "SOXS", "TECL", "TECS", "FAS", "FAZ",
    "LABU", "LABD", "TMF", "TMV", "UVXY", "NVDL", "TSLL", "BITX",
})
# fmt: on


@dataclass(frozen=True)
class Settings:
    """Every setting the desk uses. repr never shows a secret (they're Secret objects).

    Attributes:
        context_pack_tokens: [pack] token_cap, cap for each Opus context pack (spec 7.9).
        big_win_threshold_pct: [big_win] pct, gain over pot that texts
            the owner, re-arming each step (7.12).
        fred_api_key: FRED API key ("" = FRED off in practice).
        models: Model per agent role and the per-call timeout (config/models.py).
        pdt, cadences, notifier, research, fundamentals: See config/sections.py.
        sources: Data source name -> on/off.
        presets, limits: Preset name -> effective knobs / hard limits. These are read-only
            mappings of frozen dataclasses, so no code path can change a limit after load
            (spec 7.17); only config.toml can.
        books: Every book, in config order.
        trading_rpm: [trading] rpm, the broker client's request budget per book's account.
        leveraged_etfs: [trading] leveraged_etfs, upper-case symbols code treats as
            leveraged ETFs (the decider's DeciderConfig.leveraged_etfs).
        stream, signals: The market watcher's symbol cap and flag thresholds (config/watch.py).
    """

    context_pack_tokens: int
    big_win_threshold_pct: float
    fred_api_key: Secret
    models: Models
    pdt: PdtRule
    cadences: Cadences
    notifier: Notifier
    research: Research
    fundamentals: Fundamentals
    sources: Mapping[str, bool]
    presets: Mapping[str, Preset]
    limits: Mapping[str, RiskLimits]
    books: tuple[Book, ...]
    trading_rpm: int
    leveraged_etfs: frozenset[str]
    stream: Stream
    signals: Signals

    def preset_for(self, book: Book) -> Preset:
        """The trading knobs that apply to book (its own for a custom book)."""
        return book.custom_preset or self.presets[book.preset]

    def limits_for(self, book: Book) -> RiskLimits:
        """The hard risk limits that apply to book (its own for a custom book)."""
        return book.custom_limits or self.limits[book.preset]

    def secret_values(self) -> tuple[str, ...]:
        """Every configured secret's real value, for log redaction (spec 13); unset ones skipped."""
        secrets = [self.fred_api_key, self.notifier.webhook_url, self.fundamentals.finnhub_key]
        for book in self.books:
            secrets += [book.key_id, book.secret_key]
        return tuple(secret.reveal() for secret in secrets if secret.is_set())


def load_settings(path: Path | None = None) -> Settings:
    """Read config.toml over the defaults; a missing file means all defaults and no books.

    Args:
        path: The TOML file; None means tools/trading-desk/config.toml.

    Returns:
        The validated settings.

    Raises:
        ConfigError: The file can't be parsed, or has an unknown key or a bad value.
    """
    raw = _read_toml(path or DEFAULT_CONFIG_PATH)
    reject_unknown(raw, TOP_LEVEL_KEYS, "")
    presets = _parse_named(table(raw, "presets", ""), DEFAULT_PRESETS, "presets", parse_preset)
    limits = _parse_named(table(raw, "limits", ""), DEFAULT_LIMITS, "limits", parse_limits)
    pack, big_win = table(raw, "pack", ""), table(raw, "big_win", "")
    trading = table(raw, "trading", "")
    reject_unknown(pack, ("token_cap",), "pack")
    reject_unknown(big_win, ("pct",), "big_win")
    reject_unknown(trading, ("rpm", "leveraged_etfs"), "trading")
    return Settings(
        context_pack_tokens=integer(
            pack.get("token_cap", DEFAULT_CONTEXT_PACK_TOKENS),
            "pack.token_cap",
            MIN_CONTEXT_PACK_TOKENS,
        ),
        big_win_threshold_pct=number(
            big_win.get("pct", DEFAULT_BIG_WIN_THRESHOLD_PCT), "big_win.pct", 1.0
        ),
        fred_api_key=Secret(string(raw.get("fred_api_key", ""), "fred_api_key")),
        models=parse_models(table(raw, "models", "")),
        pdt=parse_pdt(table(raw, "pdt", "")),
        cadences=parse_cadences(table(raw, "cadence", "")),
        notifier=parse_notifier(table(raw, "notifier", "")),
        research=parse_research(table(raw, "research", "")),
        fundamentals=parse_fundamentals(table(raw, "fundamentals", "")),
        sources=parse_sources(table(raw, "sources", "")),
        presets=presets,
        limits=limits,
        books=_parse_books(raw.get("books", []), presets, limits),
        trading_rpm=_trading_rpm(trading.get("rpm", MAX_TRADING_RPM)),
        leveraged_etfs=symbols(
            trading.get("leveraged_etfs", sorted(DEFAULT_LEVERAGED_ETFS)), "trading.leveraged_etfs"
        ),
        stream=parse_stream(table(raw, "stream", "")),
        signals=parse_signals(table(raw, "signals", "")),
    )


def _parse_named[T](
    raw: dict[str, Any],
    defaults: Mapping[str, T],
    where: str,
    parse: Callable[[dict[str, Any], T, str], T],
) -> MappingProxyType[str, T]:
    """Lay [where.<name>] tables over the default table; unknown preset names are refused."""
    reject_unknown(raw, PRESET_NAMES, where)
    parsed = {
        name: parse(table(raw, name, where), defaults[name], f"{where}.{name}") for name in defaults
    }
    return MappingProxyType(parsed)


def _trading_rpm(value: object) -> int:
    """[trading] rpm: an integer from 1 to Alpaca's 200 per minute."""
    rpm = integer(value, "trading.rpm", 1)
    if rpm > MAX_TRADING_RPM:
        raise ConfigError(f"config: trading.rpm must be <= {MAX_TRADING_RPM}, got {rpm}")
    return rpm


def _parse_books(
    raw: object, presets: Mapping[str, Preset], limits: Mapping[str, RiskLimits]
) -> tuple[Book, ...]:
    """Every [[books]] entry, with names unique."""
    if not isinstance(raw, list):
        raise wrong_type("books", "an array of tables ([[books]])", raw)
    books = tuple(parse_book(entry, index, presets, limits) for index, entry in enumerate(raw))
    names = [book.name for book in books]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise ConfigError(f"config: duplicate book name(s) {', '.join(duplicates)}")
    return books


def _read_toml(path: Path) -> dict[str, Any]:
    """The parsed file, or {} when it doesn't exist."""
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"config: can't read {path}: {error}") from error
