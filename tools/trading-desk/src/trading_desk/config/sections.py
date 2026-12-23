"""The small config tables: intraday-margin rule, cadences, notifier, research, fundamentals
and source toggles.

Each section is a frozen dataclass with code defaults; parse_* lays a TOML table over them.
"""

from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from trading_desk.config.checks import (
    ConfigError,
    boolean,
    integer,
    money,
    number,
    reject_unknown,
    string,
)
from trading_desk.config.secret import Secret

NOTIFIER_KINDS = ("none", "webhook", "rcs")
PDT_MODES = ("intraday_margin", "legacy_count")
# Always-on sources (spec 7.10) and the on-demand agent tools (M4). All default on.
SOURCE_NAMES = (
    "alpaca_news",
    "sec_edgar",
    "fred",
    "usaspending",
    "congress_trades",
    "senate_lobbying",
    "reddit",
    "stocktwits",
    "google_trends",
)
# Faster polling than this would trip free APIs' rate limits (spec 7.4 "floor").
MIN_POLL_SECONDS = 5
# Digests of pass decisions and capped texts go at most this often (minutes, at least).
MIN_DIGEST_MINUTES = 5
# A web-reading research call needs at least this long to search and read a few pages.
MIN_RESEARCH_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class PdtRule:
    """Day-trading margin rule (spikes.md section 1). FINRA retired the PDT count on 2026-06-04.

    Attributes:
        mode: "intraday_margin" (current rule: never spend past buying power, so no deficit
            can happen) or "legacy_count" (kept behind config in case Alpaca reverts).
        intraday_multiplier_max: Most intraday buying-power multiple assumed.
        imd_call_days: Business days an intraday margin deficit (IMD) call is due in.
        imd_freeze_after_days: Business days unmet before the account is restricted.
        imd_freeze_days: Length of that restriction.
        imd_de_minimis_usd, imd_de_minimis_pct: No call if the deficit is under the lesser of
            this many dollars or this fraction of equity (0-1).
    """

    mode: str = "intraday_margin"
    intraday_multiplier_max: int = 4
    imd_call_days: int = 2
    imd_freeze_after_days: int = 5
    imd_freeze_days: int = 90
    imd_de_minimis_usd: Decimal = Decimal(1000)
    imd_de_minimis_pct: float = 0.05


@dataclass(frozen=True)
class Cadences:
    """How often each tier runs (spec 7.4-7.6). Agents may speed these up for a while.

    Attributes:
        news_poll_seconds: Core news poll interval.
        slow_poll_seconds: Slower sources' poll interval.
        triage_batch_seconds: Haiku triage batch interval (only when there are flags).
        overnight_triage_seconds: Haiku cadence outside market hours (crypto).
        premarket_time, eod_time: Opus pre-market and end-of-day runs, US/Eastern "HH:MM".
    """

    news_poll_seconds: int = 60
    slow_poll_seconds: int = 900
    triage_batch_seconds: int = 300
    overnight_triage_seconds: int = 1800
    premarket_time: str = "09:00"
    eod_time: str = "16:15"


@dataclass(frozen=True)
class Notifier:
    """Where texts go (spec 7.12): none, a webhook (public edition) or rcs_notify (private).

    Attributes:
        kind: One of NOTIFIER_KINDS.
        webhook_url: The URL for kind "webhook" (masked: URLs often carry a token).
        brief: True also logs the daily summary to the brief (private config only, spec 7.12).
        news: Text each news story triage escalated to the deciders.
        decisions: Text each decision cycle's orders with the decider's reason, and batch
            the cycles that passed into a digest.
        digest_minutes: The pass digest (and texts held back by the cap) goes at most this
            often.
        max_per_hour: Cap on news and decision texts in any hour; extras ride in the next
            digest. Decisions that placed an order always go (they replace the trade text).
    """

    kind: str = "none"
    webhook_url: Secret = field(default_factory=lambda: Secret(""))
    brief: bool = False
    news: bool = True
    decisions: bool = True
    digest_minutes: int = 120
    max_per_hour: int = 12


@dataclass(frozen=True)
class Research:
    """[research]: the web researchers (agents.research): the once-a-day pre-market call
    and the on-demand jobs a decider asks for mid-decision.

    Attributes:
        enabled: Run the pre-market call on trading days and let deciders ask for research.
        time: When, US/Eastern "HH:MM"; before [cadence] premarket_time so the ideas are in
            that run's packs.
        timeout_seconds: Wall-clock cap on the pre-market call (longer than
            call_timeout_seconds: it searches and reads pages).
        on_demand_timeout_seconds: Wall-clock cap on each on-demand job (one question); a
            job that hits it comes back "unavailable" and the decider decides without it.
    """

    enabled: bool = True
    time: str = "08:30"
    timeout_seconds: int = 1200
    on_demand_timeout_seconds: int = 300


@dataclass(frozen=True)
class Fundamentals:
    """[fundamentals]: company earnings data fetched from Finnhub (trading_desk.fundamentals).

    Attributes:
        enabled: Fetch it on trading days.
        finnhub_key: Finnhub API key (free tier). Unset turns the feature off even when
            enabled (logged once); the desk still runs.
    """

    enabled: bool = True
    finnhub_key: Secret = field(default_factory=lambda: Secret(""))


def parse_pdt(raw: dict[str, Any]) -> PdtRule:
    """[pdt] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, PdtRule.__dataclass_fields__, "pdt")
    base = PdtRule()
    return PdtRule(
        mode=string(raw.get("mode", base.mode), "pdt.mode", PDT_MODES),
        intraday_multiplier_max=integer(
            raw.get("intraday_multiplier_max", base.intraday_multiplier_max),
            "pdt.intraday_multiplier_max",
            1,
        ),
        imd_call_days=integer(raw.get("imd_call_days", base.imd_call_days), "pdt.imd_call_days", 1),
        imd_freeze_after_days=integer(
            raw.get("imd_freeze_after_days", base.imd_freeze_after_days),
            "pdt.imd_freeze_after_days",
            1,
        ),
        imd_freeze_days=integer(
            raw.get("imd_freeze_days", base.imd_freeze_days), "pdt.imd_freeze_days", 1
        ),
        imd_de_minimis_usd=money(
            raw.get("imd_de_minimis_usd", base.imd_de_minimis_usd), "pdt.imd_de_minimis_usd"
        ),
        imd_de_minimis_pct=number(
            raw.get("imd_de_minimis_pct", base.imd_de_minimis_pct),
            "pdt.imd_de_minimis_pct",
            0.0,
            1.0,
        ),
    )


def parse_cadences(raw: dict[str, Any]) -> Cadences:
    """[cadence] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, Cadences.__dataclass_fields__, "cadence")
    values: dict[str, Any] = {}
    for name, default in vars(Cadences()).items():
        where = f"cadence.{name}"
        value = raw.get(name, default)
        if name.endswith("_time"):
            values[name] = check_clock(value, where)
        else:
            values[name] = integer(value, where, MIN_POLL_SECONDS)
    return Cadences(**values)


def parse_notifier(raw: dict[str, Any]) -> Notifier:
    """[notifier]; kind "webhook" needs an http(s) webhook_url."""
    reject_unknown(raw, Notifier.__dataclass_fields__, "notifier")
    kind = string(raw.get("kind", "none"), "notifier.kind", NOTIFIER_KINDS)
    url = string(raw.get("webhook_url", ""), "notifier.webhook_url").strip()
    if kind == "webhook" and not url.startswith(("https://", "http://")):
        raise ConfigError("config: notifier.webhook_url must be an http(s) URL for kind webhook")
    base = Notifier()
    return Notifier(
        kind=kind,
        webhook_url=Secret(url),
        brief=boolean(raw.get("brief", base.brief), "notifier.brief"),
        news=boolean(raw.get("news", base.news), "notifier.news"),
        decisions=boolean(raw.get("decisions", base.decisions), "notifier.decisions"),
        digest_minutes=integer(
            raw.get("digest_minutes", base.digest_minutes),
            "notifier.digest_minutes",
            MIN_DIGEST_MINUTES,
        ),
        max_per_hour=integer(
            raw.get("max_per_hour", base.max_per_hour), "notifier.max_per_hour", 1
        ),
    )


def parse_research(raw: dict[str, Any]) -> Research:
    """[research] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, Research.__dataclass_fields__, "research")
    base = Research()
    return Research(
        enabled=boolean(raw.get("enabled", base.enabled), "research.enabled"),
        time=check_clock(raw.get("time", base.time), "research.time"),
        timeout_seconds=integer(
            raw.get("timeout_seconds", base.timeout_seconds),
            "research.timeout_seconds",
            MIN_RESEARCH_TIMEOUT_SECONDS,
        ),
        on_demand_timeout_seconds=integer(
            raw.get("on_demand_timeout_seconds", base.on_demand_timeout_seconds),
            "research.on_demand_timeout_seconds",
            MIN_RESEARCH_TIMEOUT_SECONDS,
        ),
    )


def parse_fundamentals(raw: dict[str, Any]) -> Fundamentals:
    """[fundamentals] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, Fundamentals.__dataclass_fields__, "fundamentals")
    key = string(raw.get("finnhub_key", ""), "fundamentals.finnhub_key").strip()
    enabled = boolean(raw.get("enabled", True), "fundamentals.enabled")
    return Fundamentals(enabled=enabled, finnhub_key=Secret(key))


def parse_sources(raw: dict[str, Any]) -> MappingProxyType[str, bool]:
    """[sources] toggles over all-on defaults, as a read-only mapping."""
    reject_unknown(raw, SOURCE_NAMES, "sources")
    toggles = {name: boolean(raw.get(name, True), f"sources.{name}") for name in SOURCE_NAMES}
    return MappingProxyType(toggles)


def check_clock(value: object, where: str) -> str:
    """value if it's an "HH:MM" time of day."""
    text = string(value, where)
    try:
        time.fromisoformat(text)
    except ValueError as error:
        raise ConfigError(f"config: {where} must be HH:MM, got {text!r}") from error
    return text
